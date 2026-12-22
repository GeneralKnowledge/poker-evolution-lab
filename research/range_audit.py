"""Weighted-range v2, step 1: audit of the current weighted range (user, 22 Dec 11:10: "find out precisely why the
current weighted model loses ... bad priors, incorrect action likelihoods, poor calibration, missing draw equity,
or selection bias? Separate those causes with ablations").

The tournaments are played once (slot 0 = the current Level 1 reference; the models only observe). At every
post-flop decision of slot 0 we snapshot the observation, each opponent's counted tendencies and the truth.
Every variant then rebuilds the ranges offline from the SAME snapshots, so variants differ only in the model:

  uniform          every live combo equally likely (baseline)
  current          poker/reads as it is (reproduces bench v1)
  pop_stats        current, but every player gets the population priors (do individual reads help?)
  no_pre / no_post Bayes updates only post-flop / only pre-flop (where does the gain or loss come from?)
  tau_half/tau_x2  sharper / softer action likelihoods (calibration of pi)
  mistake_05       every action keeps >= 5% for every hand (likelihoods too confident?)
  eps_05           5% floor in the prediction (overconfident beliefs?)
  draws            post-flop strength counts flush and open-ended straight draws (missing draw equity?)
  draws_tau_x2     draws + softer likelihoods

Per variant: mean log loss of the true holding (nats; lower is better), difference to uniform with a 95%
interval over tournament blocks, by field, by opponent type, by street, by what the truth was (strong / medium
/ weak made hand, draw), and calibration (how often the truth is inside the 50 / 80 / 95% credible sets).
Hidden cards are read from the simulator history for scoring only.

    PYTHONPATH=. python research/range_audit.py --seed 75 --fieldset l1 --blocks 10 --out results/range_audit_l1_75.json
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import sys
from collections import defaultdict
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.agents.opponent_model import PRIORS  # noqa: E402
from poker.evaluation.metrics import mean_ci  # noqa: E402
from poker.reads import ranges as R  # noqa: E402
from poker.reads.player import PlayerModel  # noqa: E402
from poker.reference import CURRENT, provenance  # noqa: E402
from research.level1_fields import FIELDS as L1  # noqa: E402
from research.m5_fields import FIELDS_M5  # noqa: E402
from research.m7_fields import FIELDS_M7  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive, play_tournament  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402

FIELDSETS = {"l1": L1, "m5": FIELDS_M5, "m7": FIELDS_M7}
STAT_NAMES = ("vpip", "pfr", "agg", "fold_to_bet")
POP = {s: PRIORS[s][0] for s in STAT_NAMES}
VARIANTS = {
    "uniform": None,
    "current": {},
    "pop_stats": {"pop": True},
    "no_pre": {"skip_street0": True},
    "no_post": {"skip_post": True},
    "tau_half": {"tau": R.TAU / 2},
    "tau_x2": {"tau": R.TAU * 2},
    "mistake_05": {"mistake": 0.05},
    "eps_05": {"eps": 0.05},
    "draws": {"draws": True},
    "draws_tau_x2": {"draws": True, "tau": R.TAU * 2},
}


class Snap:
    """Wraps slot 0 (observes only): snapshot at every post-flop decision."""

    def __init__(self, inner):
        self.__dict__.update(inner=inner, model=PlayerModel(), snaps=[], hand_no=0)

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def __setattr__(self, k, v):
        if k in ("model", "snaps", "hand_no"):
            self.__dict__[k] = v
        else:
            setattr(self.inner, k, v)

    def new_hand(self, seat, n):
        self.__dict__["hand_no"] += 1
        self.inner.new_hand(seat, n)

    def end_hand(self, res):
        self.model.update(res)
        self.inner.end_hand(res)

    def explain(self):
        return self.inner.explain()

    def act(self, obs):
        if obs.street > 0:
            stats = {s: R.player_stats(self.model, obs.players[s]) for s in range(obs.n_players) if s != obs.seat}
            seen = {s: self.model.hands(obs.players[s]) for s in stats}
            self.snaps.append({"hand_no": self.hand_no, "obs": copy.deepcopy(obs), "stats": stats, "seen": seen})
        return self.inner.act(obs)


# ---------- model variants (same code path as poker/reads/ranges.py, with the ablation switches) ----------

def _sig(x, tau):
    return 1.0 / (1.0 + math.exp(-x / tau))


def policy(strength, street, to_call, raises_before, st, tau, mistake):
    vpip, pfr, agg, ftb = st["vpip"], st["pfr"], st["agg"], st["fold_to_bet"]
    if street == 0:
        if to_call == 0:
            pr = _sig(strength - (1 - 0.5 * pfr), tau)
            p = {"c": 1 - pr, "r": pr}
        else:
            pfr_e, vp_e = pfr * (0.3 ** raises_before), vpip * (0.6 ** raises_before)
            pr = _sig(strength - (1 - pfr_e), tau)
            play = max(pr, _sig(strength - (1 - vp_e), tau))
            p = {"f": 1 - play, "c": play - pr, "r": pr}
    elif to_call == 0:
        pb = min(0.95, _sig(strength - (1 - 0.7 * agg), tau) + (0.25 * agg if strength < 0.35 else 0.0))
        p = {"c": 1 - pb, "r": pb}
    else:
        cont = _sig(strength - ftb, tau)
        pr = cont * _sig(strength - (1 - 0.25 * agg), tau)
        p = {"f": 1 - cont, "c": cont - pr, "r": pr}
    p = {a: max(mistake, v) for a, v in p.items()}
    z = sum(p.values())
    return {a: v / z for a, v in p.items()}


SUITS = "cdhs"
RANKS = "23456789TJQKA"


def draw_kind(hole, board) -> str | None:
    """'combo' / 'flush' / 'oesd' for a draw that uses at least one hole card (flop and turn only)."""
    if len(board) not in (3, 4):
        return None
    cards = list(hole) + list(board)
    fd = any(sum(c[1] == s for c in cards) == 4 and any(h[1] == s for h in hole) for s in SUITS)
    vals = {RANKS.index(c[0]) for c in cards}
    if 12 in vals:
        vals.add(-1)
    hv = {RANKS.index(h[0]) for h in hole} | ({-1} if any(h[0] == "A" for h in hole) else set())
    oe = False
    for lo in range(-1, 9):
        run = set(range(lo, lo + 4))
        if run <= vals and run & hv and (lo - 1 >= -1 and lo + 4 <= 12) and lo - 1 not in vals and lo + 4 not in vals:
            oe = True
    return "combo" if fd and oe else "flush" if fd else "oesd" if oe else None


DRAW_STRENGTH = {"combo": 0.85, "flush": 0.7, "oesd": 0.6}


def strengths(board, dead, draws):
    if len(board) < 3:
        return {i: R.combos()[i][1] for i in range(len(R.combos()))}
    st = dict(R.board_strength(tuple(board), dead))
    if draws:
        for i, v in st.items():
            d = draw_kind(R.combos()[i][0], board)
            if d:
                st[i] = max(v, DRAW_STRENGTH[d])
    return st


def build(snap, opts):
    """Ranges for every live opponent, rebuilt from the snapshot's public history under the variant's options."""
    obs = snap["obs"]
    tau, mistake = (opts or {}).get("tau", R.TAU), (opts or {}).get("mistake", R.MISTAKE)
    mine = set(obs.hole)
    live = {s: {i for i, (h, _) in enumerate(R.combos()) if not (set(h) & mine)} for s in snap["stats"]}
    w = {s: {i: 1.0 for i in live[s]} for s in live}
    raises = defaultdict(int)
    for e in obs.history:
        board = obs.board[: (0 if e.street == 0 else 2 + e.street)]
        if e.seat in w and e.kind != "f" and opts is not None:
            skip = (e.street == 0 and opts.get("skip_street0")) or (e.street > 0 and opts.get("skip_post"))
            if not skip:
                dead = frozenset(mine | set(board))
                st = strengths(board, dead, opts.get("draws"))
                stats = POP if opts.get("pop") else snap["stats"][e.seat]
                ws = w[e.seat]
                for i in list(ws):
                    if set(R.combos()[i][0]) & set(board):
                        del ws[i]
                        continue
                    ws[i] *= policy(st.get(i, 0.5), e.street, e.to_call, raises[e.street], stats, tau,
                                    mistake).get(e.kind, mistake)
                z = sum(ws.values()) or 1.0
                for i in ws:
                    ws[i] /= z
        if e.kind == "r":
            raises[e.street] += 1
    out = {}
    eps = (opts or {}).get("eps", R.EPS)
    for s, ws in w.items():
        if not obs.active[s]:
            continue
        ws = {i: v for i, v in ws.items() if not (set(R.combos()[i][0]) & set(obs.board))}
        n, z = len(ws), sum(ws.values()) or 1.0
        out[s] = {i: ((1 - eps) * v / z + eps / n) if opts is not None else 1.0 / n for i, v in ws.items()}
    return out


def truth_class(hole, board) -> str:
    if draw_kind(hole, board) and len(board) < 5:
        made = R.board_strength(tuple(board), frozenset(board))
        i = next(k for k, (h, _) in enumerate(R.combos()) if set(h) == set(hole))
        if made.get(i, 0) < 0.67:
            return "draw"
    i = next(k for k, (h, _) in enumerate(R.combos()) if set(h) == set(hole))
    v = R.board_strength(tuple(board), frozenset(board)).get(i, 0.5)
    return "strong" if v >= 0.85 else "medium" if v >= 0.5 else "weak"


def one(job):
    spec, fieldset, field, seed, t = job
    cfg = PRESETS["standard"]
    n = cfg.entrants
    rows = []
    for r in range(n):
        lineup = [spec] + FIELDSETS[fieldset][field]
        agents = [make(s, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, s in enumerate(lineup)]
        snap = Snap(agents[0])
        agents[0] = snap
        h = play_tournament(agents, seating_for(r, n), cfg, seed, t, r)
        hands = {k + 1: hd for k, hd in enumerate(h["hands"])}
        seating = seating_for(r, n)
        for sn in snap.snaps:
            hd = hands.get(sn["hand_no"])
            obs = sn["obs"]
            if hd is None or set(hd["hole"][obs.seat]) != set(obs.hole):
                raise RuntimeError("snapshot and history out of step")
            per = {v: build(sn, o) for v, o in VARIANTS.items()}
            for s in per["uniform"]:
                truth = set(hd["hole"][s])
                idx = next(i for i in per["uniform"][s] if set(R.combos()[i][0]) == truth)
                row = {"t": t, "field": field, "street": obs.street, "seen": sn["seen"][s],
                       "opp": lineup[seating[s]] if s < len(seating) else "?",
                       "truth": truth_class(tuple(hd["hole"][s]), tuple(obs.board))}
                for v, rs in per.items():
                    p = rs[s]
                    pt = p[idx]
                    row[v] = -math.log(pt)
                    if v in ("current", "draws", "draws_tau_x2", "tau_x2"):
                        row[v + "_above"] = sum(x for x in p.values() if x > pt)
                rows.append(row)
    return rows


def ci_diff(rows, a, b="uniform"):
    blk = defaultdict(list)
    for x in rows:
        blk[(x["field"], x["t"])].append(x[a] - x[b])
    m, lo, hi = mean_ci([sum(v) / len(v) for v in blk.values()])
    return {"mean": round(m, 4), "ci95": [round(lo, 4), round(hi, 4)]}


def summary(rows):
    out = {"n": len(rows), "loss": {v: round(sum(x[v] for x in rows) / len(rows), 4) for v in VARIANTS}}
    out["minus_uniform"] = {v: ci_diff(rows, v) for v in VARIANTS if v != "uniform"}
    out["coverage"] = {v: {str(c): round(sum(x[v + "_above"] < c for x in rows) / len(rows), 3)
                           for c in (0.5, 0.8, 0.95)} for v in ("current", "tau_x2", "draws", "draws_tau_x2")}
    return out


def by(rows, key):
    g = defaultdict(list)
    for x in rows:
        g[x[key]].append(x)
    return {k: {"n": len(v), **{m: round(sum(x[m] for x in v) / len(v) - sum(x["uniform"] for x in v) / len(v), 4)
                                for m in ("current", "pop_stats", "no_pre", "no_post", "tau_x2", "draws",
                                          "draws_tau_x2")}}
            for k, v in sorted(g.items(), key=lambda kv: str(kv[0]))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default=CURRENT)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--fieldset", choices=list(FIELDSETS), default="l1")
    ap.add_argument("--blocks", type=int, default=10)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    check_seed(a.seed)
    jobs = [(a.spec, a.fieldset, f, a.seed, t) for f in FIELDSETS[a.fieldset] for t in range(a.blocks)]
    rows = []
    with Pool(a.workers) as p:
        for r in p.imap_unordered(one, jobs):
            rows += r
    seen_b = [(0, 10), (10, 30), (30, 60), (60, 10**9)]
    for x in rows:
        x["seen_band"] = next(f"{lo}-{hi}" for lo, hi in seen_b if lo <= x["seen"] < hi)
    res = {"seed": a.seed, "fieldset": a.fieldset, "blocks": a.blocks, "spec": a.spec,
           "provenance": provenance(a.spec), "variants": VARIANTS, "all": summary(rows),
           "by_field": by(rows, "field"), "by_opponent": by(rows, "opp"), "by_street": by(rows, "street"),
           "by_truth": by(rows, "truth"), "by_hands_seen": by(rows, "seen_band"),
           "note": "loss = mean -log p(true holding), nats; by_* tables give variant minus uniform (negative = better)"}
    print(json.dumps({"n": len(rows), "minus_uniform": res["all"]["minus_uniform"]}, indent=1))
    json.dump(res, open(a.out, "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
