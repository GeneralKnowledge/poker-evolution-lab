"""Prediction bench v1 (M3): the basic player / card / action models against the baselines.

Holdings, scored at every post-flop decision of slot 0 for every opponent still in the hand:
  uniform   every live combo equally likely
  widths    the Level 1 reference's own belief (top-width share, from its receipt), EPS floor
  weighted  poker/reads: weighted 1,326-combo range updated by every public action, EPS floor
Actions, scored at every opponent action slot 0 sees between its own decisions, predicted from the history
before that action:
  prior     population tendencies (the OpponentModel priors)
  stats     the player's counted tendencies, no cards (poker.reads.actions.stats_only)
  weighted  sum over the weighted range of the per-hand policy (poker.reads.actions.predict)
Measured separately (user, 21 Dec 20:49): range quality (holdings log loss, also on showdown hands only),
action log loss, action calibration (ECE), confidence calibration (how often the truth lies inside the belief's
50 / 80 / 95% credible sets), learning speed (log loss by hands seen of that opponent), and unfamiliar players
(--fieldset m5 / m7). Slot 0 plays the reference, so no decision depends on these models (independent of M4).
Metrics: mean log loss (nats) with a 95% interval over tournament blocks for each model and the difference
to the best baseline; holdings coverage; action calibration (ECE over 10 equal-count bins of the predicted
probability of the action that happened vs all actions). Every prediction is fingerprinted before the truth is
read. Truth (all hole cards) comes from the simulator history, for scoring only.

    PYTHONPATH=. python research/predict_bench_v1.py --seed 51 --blocks 10 --out results/predict_bench_v1_51.json
"""
from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import math
import sys
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.evaluation.metrics import mean_ci  # noqa: E402
from poker.agents.opponent_model import PRIORS  # noqa: E402
from poker.reads.actions import predict, stats_only  # noqa: E402
from poker.reads.player import PlayerModel  # noqa: E402
from poker.reads.ranges import combos, player_stats, ranges_for  # noqa: E402
from research.level1_fields import FIELDS as L1  # noqa: E402
from research.m5_fields import FIELDS_M5  # noqa: E402
from research.m7_fields import FIELDS_M7  # noqa: E402

FIELDSETS = {"l1": L1, "m5": FIELDS_M5, "m7": FIELDS_M7}
FIELDS = {**L1, **FIELDS_M5, **FIELDS_M7}
from research.predict_bench import score as widths_score  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive, play_tournament  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from sng.situations import history_decisions  # noqa: E402
from tournaments.opponents import make  # noqa: E402

PRIOR_STATS = {s: PRIORS[s][0] for s in ("vpip", "pfr", "agg", "fold_to_bet")}


class Observer:
    """Wraps slot 0 (logging only): keeps its own PlayerModel and makes predictions at every decision."""

    def __init__(self, inner):
        self.__dict__.update(inner=inner, model=PlayerModel(), holdings=[], actions=[], seen=0, hand_id=0)

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def __setattr__(self, k, v):
        if k in ("model", "holdings", "actions", "seen", "hand_id"):
            self.__dict__[k] = v
        else:
            setattr(self.inner, k, v)

    def new_hand(self, seat, n):
        self.__dict__["seen"] = 0
        self.__dict__["hand_id"] += 1
        self.inner.new_hand(seat, n)

    def end_hand(self, res):
        self.model.update(res)
        self.inner.end_hand(res)

    def explain(self):
        return self.inner.explain()

    def act(self, obs):
        # actions of others since our last decision, each predicted from the history before it
        for j in range(self.seen, len(obs.history)):
            e = obs.history[j]
            if e.seat == obs.seat:
                continue
            nb = 0 if e.street == 0 else 2 + e.street
            folded = {x.seat for x in obs.history[:j] if x.kind == "f"}
            act_pre = [s not in folded for s in range(obs.n_players)]  # in the hand before this action
            pre = dataclasses.replace(obs, history=obs.history[:j], board=obs.board[:nb], street=e.street,
                                      active=act_pre)
            rs = ranges_for(pre, self.model)
            if e.seat not in rs:
                continue
            raises = sum(1 for x in obs.history[:j] if x.street == e.street and x.kind == "r")
            dead = frozenset(set(obs.hole) | set(pre.board))
            st = player_stats(self.model, obs.players[e.seat])
            pw = predict(rs[e.seat], pre.board, dead, e.street, e.to_call, raises, st)
            ps = stats_only(e.street, e.to_call, st)
            pp = stats_only(e.street, e.to_call, PRIOR_STATS)
            self.actions.append({"kind": e.kind, "weighted": pw, "stats": ps, "prior": pp, "street": e.street})
        self.__dict__["seen"] = len(obs.history) + 1
        if obs.street > 0:
            rs = ranges_for(obs, self.model)
            for s, r in rs.items():
                p = r.probs()
                fp = hashlib.sha256(json.dumps(sorted(p.items())).encode()).hexdigest()[:12]
                self.holdings.append({"hand": self.hand_id, "seat": s, "p": p, "fp": fp,
                                      "seen": self.model.hands(obs.players[s])})
        return self.inner.act(obs)


def ll(dist, kind):
    return -math.log(max(1e-9, dist.get(kind, 0.0)))


def one(job):
    spec, field, seed, t = job
    cfg = PRESETS["standard"]
    n = cfg.entrants
    hold, acts = [], []
    for r in range(n):
        lineup = [f"receipt:{spec}"] + FIELDS[field]
        agents = [make(s, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, s in enumerate(lineup)]
        obsr = Observer(agents[0])
        agents[0] = obsr
        h = play_tournament(agents, seating_for(r, n), cfg, seed, t, r)
        rec = obsr.inner.receipts
        hands = {hd["h"]: hd for hd in h["hands"]}
        mine = [(hh, k, o) for hh, k, e, o, _ in history_decisions(h) if e == 0]
        # holdings: align our predictions with the reference's widths at the same decisions
        q = iter(obsr.holdings)
        hp = list(q)
        k = 0
        for (hh, kk, o), rc in zip(mine, rec):
            if o.street == 0:
                continue
            opp = [s for s in range(o.n_players) if s != o.seat and o.active[s]]
            widths = rc["why"].get("widths") or []
            hd = hands[hh]
            dead = set(o.hole) | set(o.board)
            for j, s in enumerate(opp):
                pred = hp[k]
                k += 1
                truth = set(hd["hole"][s])
                idx = next(i for i in pred["p"] if set(combos()[i][0]) == truth)
                pt = pred["p"][idx]
                mass_above = sum(v for v in pred["p"].values() if v > pt)  # truth is inside the q-set iff < q
                row = {"t": t, "fp": pred["fp"], "ll_weighted": -math.log(pt), "seen": pred["seen"],
                       "mass_above": mass_above, "showdown": bool(hd["showdown"][s]), "street": o.street}
                sc = widths_score(widths[j], dead, hd["hole"][s]) if len(widths) == len(opp) else None
                if sc:
                    row.update(ll_uniform=sc["ll_uniform"], ll_widths=sc["ll_widths"])
                else:
                    row.update(ll_uniform=math.log(sc["live"]) if sc else math.log(len(pred["p"])), ll_widths=None)
                hold.append(row)
        for a in obsr.actions:
            acts.append({"t": t, "street": a["street"], "kind": a["kind"],
                         **{m: ll(a[m], a["kind"]) for m in ("prior", "stats", "weighted")},
                         "p_weighted": a["weighted"].get(a["kind"], 0.0), "dist_weighted": a["weighted"]})
    return field, hold, acts


def block_ci(rows, a, b=None):
    blk = {}
    for x in rows:
        if x.get(a) is None or (b and x.get(b) is None):
            continue
        s = blk.setdefault(x["t"], [0.0, 0])
        s[0] += x[a] - (x[b] if b else 0.0)
        s[1] += 1
    m, lo, hi = mean_ci([s[0] / s[1] for s in blk.values()])
    return {"mean": round(m, 4), "ci95": [round(lo, 4), round(hi, 4)]}


SEEN = [(0, 10), (10, 30), (30, 60), (60, 10**9)]
CRED = (0.5, 0.8, 0.95)


def holdings_extra(H) -> dict:
    """Learning speed (log loss by hands seen of that opponent), credible-set coverage (is the belief's
    confidence calibrated?), and the showdown-only subset (cards a real observer would see revealed)."""
    out = {"by_hands_seen": {}, "credible_coverage": {}, "showdown_only": {}}
    for lo, hi in SEEN:
        q = [x for x in H if lo <= x["seen"] < hi and x.get("ll_widths") is not None]
        if q:
            out["by_hands_seen"][f"{lo}-{hi if hi < 10**9 else 'up'}"] = {
                "n": len(q), "weighted": round(sum(x["ll_weighted"] for x in q) / len(q), 4),
                "uniform": round(sum(x["ll_uniform"] for x in q) / len(q), 4),
                "widths": round(sum(x["ll_widths"] for x in q) / len(q), 4)}
    for c in CRED:
        out["credible_coverage"][str(c)] = round(sum(x["mass_above"] < c for x in H) / max(1, len(H)), 4)
    sd = [x for x in H if x["showdown"]]
    if sd:
        out["showdown_only"] = {"n": len(sd), "weighted": round(sum(x["ll_weighted"] for x in sd) / len(sd), 4),
                                "uniform": round(sum(x["ll_uniform"] for x in sd) / len(sd), 4)}
    return out


def ece(acts, bins=10):
    pts = []
    for a in acts:
        for k, p in a["dist_weighted"].items():
            pts.append((p, 1.0 if k == a["kind"] else 0.0))
    pts.sort()
    if not pts:
        return None
    size = max(1, len(pts) // bins)
    err = 0.0
    for i in range(0, len(pts), size):
        b = pts[i:i + size]
        err += len(b) * abs(sum(p for p, _ in b) / len(b) - sum(y for _, y in b) / len(b))
    return round(err / len(pts), 4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default="e1b_hu")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=10)
    ap.add_argument("--fieldset", choices=list(FIELDSETS), default="l1",
                    help="l1 = the Level 1 fields; m5 / m7 = unfamiliar opponents (adversarial, human-like)")
    ap.add_argument("--fields", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    check_seed(a.seed)
    a.fields = a.fields or list(FIELDSETS[a.fieldset])
    jobs = [(a.spec, f, a.seed, t) for f in a.fields for t in range(a.blocks)]
    res = {"seed": a.seed, "blocks": a.blocks, "fieldset": a.fieldset, "fields": {},
           "independent_of_decisions": "slot 0 plays the Level 1 reference; the models only observe"}
    allh, alla = [], []
    with Pool(4) as p:
        per = {}
        for field, hold, acts in p.imap(one, jobs):
            ph, pa = per.setdefault(field, ([], []))
            ph += hold
            pa += acts
    for field in a.fields + ["all"]:
        H, A = (allh, alla) if field == "all" else per[field]
        if field != "all":
            allh += H
            alla += A
        res["fields"][field] = {
            "holdings": {"n": len(H), "uniform": block_ci(H, "ll_uniform"), "widths": block_ci(H, "ll_widths"),
                         "weighted": block_ci(H, "ll_weighted"),
                         "weighted_minus_uniform": block_ci(H, "ll_weighted", "ll_uniform"),
                         "weighted_minus_widths": block_ci(H, "ll_weighted", "ll_widths"), **holdings_extra(H)},
            "actions": {"n": len(A), "prior": block_ci(A, "prior"), "stats": block_ci(A, "stats"),
                        "weighted": block_ci(A, "weighted"),
                        "weighted_minus_stats": block_ci(A, "weighted", "stats"), "ece_weighted": ece(A)},
        }
        print(field, json.dumps(res["fields"][field]))
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
