"""Range v3 diagnostics (user, 22 Dec 12:31): does predicting a player's ACTIONS well go with predicting their
HOLDINGS well? How does the trust mixture move over a session? Are the ranges sharp enough to be useful?

Replays the frozen held-out runs exactly (same code at 60f66e4, same seeds, same settings; deterministic) and
additionally logs, for every public action of every opponent: the action's predictive probability under the v3
mixture, under full trust (tau = 1) and under a card-free baseline (the fitted tables' population frequency for
that street and facing a bet, no cards). Holdings are scored as in the frozen run. Nothing here changes the verdict.

    PYTHONPATH=. python research/range_v3_diag.py --fieldset heldout_m5 --seed 9912 --out results/range_v3_diag_m5_9912.json
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import defaultdict
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.reads import ranges as R  # noqa: E402
from poker.reads import selfcheck as SC  # noqa: E402
from poker.reads.ranges_v2 import Tables  # noqa: E402
from research import range_v3_eval as E  # noqa: E402
from research.range_audit import build as build_v1  # noqa: E402
from research.range_v2_eval import FIELDSETS  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive, play_tournament  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402


class LoggingCheck(SC.SelfCheck):
    """SelfCheck that also logs each action's predictive probabilities (behaviour unchanged)."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.alog = []

    def observe(self, obs, stats_of, hand_key):
        if hand_key != self.hand_key:
            self._new_hand(hand_key, obs)
        new = obs.history[self.done:]
        before = {}
        for e in new:
            if e.seat in self.lw and obs.players[e.seat] not in before:
                before[obs.players[e.seat]] = self.weights(obs.players[e.seat])
        # replicate the predictive computation for logging, then run the real update
        mine = set(obs.hole)
        start = obs.start_stacks or obs.stacks
        raises = dict(self.raises)
        lw_copy = {s: [dict(d) for d in per] for s, per in self.lw.items()}
        for e in new:
            if e.seat in lw_copy:
                nb = 0 if e.street == 0 else 2 + e.street
                board = tuple(obs.board[:nb])
                dead = frozenset(mine | set(board))
                bins = SC.strength_bins(board, dead)
                ctx = SC.context(e.street, e.to_call, raises.get(e.street, 0), obs.position(e.seat),
                                 start[e.seat] / max(1, obs.bb), e.pot_before)
                v, n = stats_of(e.seat)
                sty = SC.vpip_band(v) if n >= SC.MIN_STYLE_HANDS else -1
                w = self.weights(obs.players[e.seat])
                preds = []
                for k, tau in enumerate(self.taus):
                    lw = {i: x for i, x in lw_copy[e.seat][k].items() if i in bins}
                    m = max(lw.values())
                    z = sum(math.exp(x - m) for x in lw.values())
                    pred, new_lw = 0.0, {}
                    for i, x in lw.items():
                        sb, dr = bins[i]
                        q = SC._tempered(self.t.prob(ctx, sb, dr, sty), tau).get(e.kind, 1e-6)
                        pred += math.exp(x - m) / z * q
                        new_lw[i] = x + math.log(max(q, 1e-9))
                    lw_copy[e.seat][k] = new_lw
                    preds.append(pred)
                cf = _card_free(self.t, e.street, e.to_call).get(e.kind, 1e-6)
                self.alog.append({"name": obs.players[e.seat], "street": e.street, "kind": e.kind,
                                  "mix": sum(wk * pk for wk, pk in zip(w, preds)), "sharp": preds[0],
                                  "card_free": cf, "w": w})
                if e.kind == "f":
                    del lw_copy[e.seat]
            if e.kind == "r":
                raises[e.street] = raises.get(e.street, 0) + 1
        super().observe(obs, stats_of, hand_key)


def _card_free(t: Tables, street, to_call) -> dict:
    c = t.counts.get(f"({street}, {1 if to_call > 0 else 0})")
    acts = ("f", "c", "r") if to_call > 0 else ("c", "r")
    idx = {"f": 0, "c": 1, "r": 2}
    z = sum(c[idx[a]] for a in acts)
    return {a: c[idx[a]] / z for a in acts}


def one(job):
    fieldset, field, seed, t = job
    cfg = PRESETS["standard"]
    n = cfg.entrants
    out = []
    for r in range(n):
        lineup = ["e1b_hu_sc"] + FIELDSETS[fieldset][field]
        agents = [make(s, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, s in enumerate(lineup)]
        ob = E.Obs3(agents[0], {"V": (0.995, E.SHARP)})
        ob.checks["V"] = LoggingCheck(E.TABLES, prior=E.SHARP, forget=0.995)
        agents[0] = ob
        h = play_tournament(agents, seating_for(r, n), cfg, seed, t, r)
        hands = {k + 1: hd for k, hd in enumerate(h["hands"])}
        seating = seating_for(r, n)
        name_type = {}
        hold = []
        for sn in ob.snaps:
            hd, obs = hands[sn["hand_no"]], sn["obs"]
            U = build_v1(sn, None)
            for s, p in sn["v3"]["V"].items():
                truth = set(hd["hole"][s])
                idx = next(i for i in U[s] if set(R.combos()[i][0]) == truth)
                name_type[obs.players[s]] = lineup[seating[s]]
                ps = sorted(p.values(), reverse=True)
                acc, k80 = 0.0, 0
                for x in ps:
                    if acc >= 0.8:
                        break
                    acc += x
                    k80 += 1
                hold.append({"name": obs.players[s], "seen": sn["seen"][s], "V": -math.log(p[idx]),
                             "U": -math.log(U[s][idx]), "set80": k80, "live": len(p),
                             "w": sn["w"]["V"][s]})
        acts = ob.checks["V"].alog
        for x in acts:
            name_type.setdefault(x["name"], "?")
        out.append({"t": t, "r": r, "field": field, "types": name_type, "hold": hold, "acts": acts})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tables", default="results/range_v2_tables.json")
    ap.add_argument("--fieldset", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=10)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    check_seed(a.seed, allow_confirm=True)
    jobs = [(a.fieldset, f, a.seed, t) for f in FIELDSETS[a.fieldset] for t in range(a.blocks)]
    games = []
    with Pool(4, initializer=E._init, initargs=(a.tables,)) as p:
        for g in p.imap_unordered(one, jobs):
            games += g
    # per player-instance (one opponent in one tournament)
    inst = []
    for g in games:
        for name, typ in g["types"].items():
            H = [x for x in g["hold"] if x["name"] == name]
            A = [x for x in g["acts"] if x["name"] == name]
            if len(H) < 5 or len(A) < 10:
                continue
            inst.append({"type": typ, "n_hold": len(H), "n_act": len(A),
                         "act_gain": statistics.mean(math.log(max(x["mix"], 1e-9)) - math.log(max(x["card_free"], 1e-9)) for x in A),
                         "act_gain_sharp": statistics.mean(math.log(max(x["sharp"], 1e-9)) - math.log(max(x["card_free"], 1e-9)) for x in A),
                         "hold_gain": statistics.mean(x["U"] - x["V"] for x in H),
                         "trust1": statistics.mean(x["w"][0] for x in H)})

    def spearman(xs, ys):
        def rank(v):
            o = sorted(range(len(v)), key=lambda i: v[i])
            r = [0] * len(v)
            for k, i in enumerate(o):
                r[i] = k
            return r
        rx, ry = rank(xs), rank(ys)
        return round(statistics.correlation(rx, ry), 3) if len(xs) > 2 else None
    by_type = defaultdict(list)
    for x in inst:
        by_type[x["type"].split(",")[0]].append(x)
    res = {"seed": a.seed, "fieldset": a.fieldset, "instances": len(inst),
           "corr_action_gain_vs_holding_gain": spearman([x["act_gain"] for x in inst], [x["hold_gain"] for x in inst]),
           "corr_trust1_vs_holding_gain": spearman([x["trust1"] for x in inst], [x["hold_gain"] for x in inst]),
           "by_type": {k: {"n": len(v), "action_gain_nats": round(statistics.mean(x["act_gain"] for x in v), 4),
                           "action_gain_sharp_nats": round(statistics.mean(x["act_gain_sharp"] for x in v), 4),
                           "holding_gain_nats": round(statistics.mean(x["hold_gain"] for x in v), 4),
                           "trust_tau1": round(statistics.mean(x["trust1"] for x in v), 3),
                           "corr_action_vs_holding": spearman([x["act_gain"] for x in v], [x["hold_gain"] for x in v])}
                       for k, v in sorted(by_type.items())}}
    # trust over the session and sharpness
    allh = [(g, x) for g in games for x in g["hold"]]
    bands = ((0, 10), (10, 30), (30, 60), (60, 10**9))
    res["trust_by_hands_seen"] = {}
    for lo, hi in bands:
        sel = [(g, x) for g, x in allh if lo <= x["seen"] < hi]
        typ = defaultdict(list)
        for g, x in sel:
            typ[g["types"].get(x["name"], "?").split(",")[0]].append(x["w"])
        res["trust_by_hands_seen"][f"{lo}-{hi if hi < 10**9 else 'up'}"] = {
            t: [round(statistics.mean(w[j] for w in ws), 3) for j in range(4)] for t, ws in sorted(typ.items())}
    res["sharpness"] = {"mean_combos_in_80pct_set": round(statistics.mean(x["set80"] for _, x in allh), 1),
                        "mean_live_combos": round(statistics.mean(x["live"] for _, x in allh), 1),
                        "uniform_80pct_set": "0.8 x live combos"}
    print(json.dumps({k: v for k, v in res.items() if k != "trust_by_hands_seen"}, indent=1))
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
