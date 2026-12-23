"""Range v3 (self-checking uncertainty): score against U, C (v1), K (v2 frozen) on identical snapshots.

The self-check runs LIVE inside the observer (it must see every public action in order), so each configuration is
its own SelfCheck instance fed the same observations. --tune scores a grid of forgetting rates and priors (training
population only). Held-out field sets need --heldout.

    PYTHONPATH=. python research/range_v3_eval.py --tables results/range_v2_tables.json --seed 83 --tune \
        --out results/range_v3_tune_83.json
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import sys
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.reads import ranges as R  # noqa: E402
from poker.reads.player import PlayerModel  # noqa: E402
from poker.reads.ranges_v2 import Tables, build_ranges  # noqa: E402
from poker.reads.selfcheck import SelfCheck  # noqa: E402
from poker.reference import CURRENT, provenance  # noqa: E402
from research.range_audit import build as build_v1, truth_class  # noqa: E402
from research.range_v2_eval import FIELDSETS, by, summary  # noqa: E402
from research.range_v2_fit import HELDOUT_TYPES  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive, play_tournament  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402

FLAT, SHARP, VSHARP = (0.25, 0.25, 0.25, 0.25), (0.4, 0.3, 0.2, 0.1), (0.7, 0.15, 0.1, 0.05)
PRIORS_BY_NAME = {"flat": FLAT, "sharp": SHARP, "vsharp": VSHARP}
GRID = {f"V_f{f}_{pn}": (f, p) for f in (0.95, 0.98, 0.995) for pn, p in (("flat", FLAT), ("sharp", SHARP))}
GRID2 = {f"V_f{f}_vsharp": (f, VSHARP) for f in (0.98, 0.995)}  # second tuning pass (same seed 83)
TABLES = None


def _init(path):
    global TABLES
    TABLES = Tables.load(path)


class Obs3:
    def __init__(self, inner, configs):
        self.__dict__.update(inner=inner, model=PlayerModel(), snaps=[], hand_no=0,
                             checks={k: SelfCheck(TABLES, prior=p, forget=f) for k, (f, p) in configs.items()})

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def __setattr__(self, k, v):
        if k in ("model", "snaps", "hand_no", "checks"):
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
        stats = {s: R.player_stats(self.model, obs.players[s]) for s in range(obs.n_players) if s != obs.seat}
        seen = {s: self.model.hands(obs.players[s]) for s in stats}

        def stats_of(s):
            return stats[s]["vpip"], seen[s]
        for sc in self.checks.values():
            sc.observe(obs, stats_of, self.hand_no)
        if obs.street > 0:
            self.snaps.append({"hand_no": self.hand_no, "obs": copy.deepcopy(obs), "stats": stats, "seen": seen,
                               "v3": {k: sc.ranges(obs) for k, sc in self.checks.items()},
                               "w": {k: {s: sc.weights(obs.players[s]) for s in stats} for k, sc in self.checks.items()}})
        return self.inner.act(obs)


def one(job):
    fieldset, field, seed, t, configs = job
    cfg = PRESETS["standard"]
    n = cfg.entrants
    rows = []
    for r in range(n):
        lineup = [CURRENT] + FIELDSETS[fieldset][field]
        agents = [make(s, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, s in enumerate(lineup)]
        ob = Obs3(agents[0], configs)
        agents[0] = ob
        h = play_tournament(agents, seating_for(r, n), cfg, seed, t, r)
        hands = {k + 1: hd for k, hd in enumerate(h["hands"])}
        seating = seating_for(r, n)
        for sn in ob.snaps:
            hd, obs = hands.get(sn["hand_no"]), sn["obs"]
            if hd is None or set(hd["hole"][obs.seat]) != set(obs.hole):
                raise RuntimeError("snapshot and history out of step")

            def stats_of(s, sn=sn):
                return sn["stats"][s]["vpip"], sn["seen"][s]
            per = {"U": build_v1(sn, None), "C": build_v1(sn, {}),
                   "K": build_ranges(obs, stats_of, TABLES, "K", temp=1.0, lam=0.9), **sn["v3"]}
            for s in per["U"]:
                truth = set(hd["hole"][s])
                idx = next(i for i in per["U"][s] if set(R.combos()[i][0]) == truth)
                opp = lineup[seating[s]]
                row = {"t": t, "field": field, "street": obs.street, "opp": opp, "seen": sn["seen"][s],
                       "heldout_type": opp.split(",")[0] in HELDOUT_TYPES,
                       "truth": truth_class(tuple(hd["hole"][s]), tuple(obs.board))}
                for name, rs in per.items():
                    p = rs[s]
                    pt = p.get(idx, 1e-12)
                    row[name] = -math.log(pt)
                    row[name + "_above"] = sum(x for x in p.values() if x > pt)
                for k, w in sn["w"].items():
                    row[k + "_w"] = w[s]
                rows.append(row)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tables", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--fieldset", choices=list(FIELDSETS), default="train")
    ap.add_argument("--heldout", action="store_true")
    ap.add_argument("--blocks", type=int, default=4)
    ap.add_argument("--tune", action="store_true")
    ap.add_argument("--forget", type=float, default=0.98)
    ap.add_argument("--prior", choices=list(PRIORS_BY_NAME), default="sharp")
    ap.add_argument("--grid2", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.fieldset != "train" and not a.heldout:
        raise SystemExit("held-out field sets are for the frozen pre-registered evaluation only (--heldout)")
    if a.tune and a.fieldset != "train":
        raise SystemExit("tuning only on the training population")
    purpose = check_seed(a.seed, allow_confirm=a.heldout)
    configs = (GRID2 if a.grid2 else GRID) if a.tune else {"V": (a.forget, PRIORS_BY_NAME[a.prior])}
    jobs = [(a.fieldset, f, a.seed, t, configs) for f in FIELDSETS[a.fieldset] for t in range(a.blocks)]
    rows = []
    with Pool(a.workers, initializer=_init, initargs=(a.tables,)) as pool:
        for r in pool.imap_unordered(one, jobs):
            rows += r
    names = ["U", "C", "K", *configs]
    for x in rows:
        x["seen_band"] = next(f"{lo}-{hi}" for lo, hi in ((0, 10), (10, 30), (30, 60), (60, 10**9)) if lo <= x["seen"] < hi)
    res = {"seed": a.seed, "seed_purpose": purpose, "fieldset": a.fieldset, "blocks": a.blocks, "tune": a.tune,
           "configs": configs, "provenance": provenance(CURRENT), "all": summary(rows, names),
           "heldout_types_only": summary([x for x in rows if x["heldout_type"]], names),
           "by_field": by(rows, "field", names), "by_opponent": by(rows, "opp", names),
           "by_street": by(rows, "street", names), "by_truth": by(rows, "truth", names),
           "by_hands_seen": by(rows, "seen_band", names),
           "mean_weights": {k: {o: [round(sum(x[k + "_w"][j] for x in rows if x["opp"] == o) /
                                         max(1, sum(1 for x in rows if x["opp"] == o)), 3) for j in range(4)]
                                for o in sorted({x["opp"] for x in rows})} for k in configs},
           "note": "loss = mean -log p(true holding), nats; by_* = minus uniform; weights over tau (1, .5, .25, 0)"}
    print(json.dumps({"n": len(rows), "loss": res["all"]["loss"]}, indent=1))
    json.dump(res, open(a.out, "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
