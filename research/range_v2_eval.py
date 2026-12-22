"""Weighted-range v2: score the arms on identical snapshots (same snapshot method as research/range_audit.py).

Arms: U uniform, C current v1 (poker/reads), P / S / A / K (poker/reads/ranges_v2.py) at given temperature and
mixing weight. --tune scores a grid of temperatures (and lambda for K) so they can be chosen on a TRAINING
population dev seed; --fieldset train|heldout_m5|heldout_m7 picks the fields. Held-out field sets are refused
without --heldout (they are for the frozen pre-registered evaluation only).

    PYTHONPATH=. python research/range_v2_eval.py --tables results/range_v2_tables.json --seed 81 --fieldset train \
        --tune --out results/range_v2_tune_81.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.evaluation.metrics import mean_ci  # noqa: E402
from poker.reads import ranges as R  # noqa: E402
from poker.reads.ranges_v2 import Tables, build_ranges  # noqa: E402
from poker.reference import CURRENT, provenance  # noqa: E402
from research.m5_fields import FIELDS_M5  # noqa: E402
from research.m7_fields import FIELDS_M7  # noqa: E402
from research.range_audit import Snap, build as build_v1, truth_class  # noqa: E402
from research.range_v2_fit import HELDOUT_TYPES, TRAIN_FIELDS  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive, play_tournament  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402

FIELDSETS = {"train": TRAIN_FIELDS,
             "heldout_m5": {k: FIELDS_M5[k] for k in ("adv_deceivers", "adv_mixed")},
             "heldout_m7": FIELDS_M7}
TEMPS = (0.3, 0.5, 0.7, 1.0)
LAMS = (0.3, 0.6, 0.9)
TABLES = None


def _init(path):
    global TABLES
    TABLES = Tables.load(path)


def variants(tune, temp, lam):
    v = {"U": None, "C": ("v1",)}
    if tune:
        for t in TEMPS:
            v[f"P_t{t}"], v[f"S_t{t}"], v[f"A_t{t}"] = ("P", t, lam), ("S", t, lam), ("A", t, lam)
            for la in LAMS:
                v[f"K_t{t}_l{la}"] = ("K", t, la)
    else:
        for arm in "PSAK":
            v[arm] = (arm, temp, lam)
    return v


def one(job):
    fieldset, field, seed, t, tune, temp, lam = job
    cfg = PRESETS["standard"]
    n = cfg.entrants
    rows = []
    V = variants(tune, temp, lam)
    for r in range(n):
        lineup = [CURRENT] + FIELDSETS[fieldset][field]
        agents = [make(s, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, s in enumerate(lineup)]
        snap = Snap(agents[0])
        agents[0] = snap
        h = play_tournament(agents, seating_for(r, n), cfg, seed, t, r)
        hands = {k + 1: hd for k, hd in enumerate(h["hands"])}
        seating = seating_for(r, n)
        for sn in snap.snaps:
            hd, obs = hands.get(sn["hand_no"]), sn["obs"]
            if hd is None or set(hd["hole"][obs.seat]) != set(obs.hole):
                raise RuntimeError("snapshot and history out of step")
            stats = sn["stats"]

            def stats_of(s):
                return stats[s]["vpip"], sn["seen"][s]
            per = {}
            for name, v in V.items():
                if v is None:
                    per[name] = build_v1(sn, None)
                elif v[0] == "v1":
                    per[name] = build_v1(sn, {})
                else:
                    per[name] = build_ranges(obs, stats_of, TABLES, v[0], temp=v[1], lam=v[2])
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
                rows.append(row)
    return rows


def ci_diff(rows, a, b):
    blk = defaultdict(list)
    for x in rows:
        blk[(x["field"], x["t"])].append(x[a] - x[b])
    m, lo, hi = mean_ci([sum(v) / len(v) for v in blk.values()])
    return {"mean": round(m, 4), "ci95": [round(lo, 4), round(hi, 4)]}


def summary(rows, names):
    if not rows:
        return {"n": 0}
    out = {"n": len(rows), "loss": {v: round(sum(x[v] for x in rows) / len(rows), 4) for v in names}}
    out["minus_U"] = {v: ci_diff(rows, v, "U") for v in names if v != "U"}
    out["minus_C"] = {v: ci_diff(rows, v, "C") for v in names if v not in ("U", "C")}
    out["coverage"] = {v: {str(c): round(sum(x[v + "_above"] < c for x in rows) / len(rows), 3)
                           for c in (0.5, 0.8, 0.95)} for v in names}
    return out


def by(rows, key, names):
    g = defaultdict(list)
    for x in rows:
        g[x[key]].append(x)
    return {str(k): {"n": len(v), **{m: round(sum(x[m] - x["U"] for x in v) / len(v), 4) for m in names if m != "U"}}
            for k, v in sorted(g.items(), key=lambda kv: str(kv[0]))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tables", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--fieldset", choices=list(FIELDSETS), default="train")
    ap.add_argument("--heldout", action="store_true", help="required for held-out field sets (frozen evaluation)")
    ap.add_argument("--blocks", type=int, default=6)
    ap.add_argument("--tune", action="store_true")
    ap.add_argument("--temp", type=float, default=1.0)
    ap.add_argument("--lam", type=float, default=0.5)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.fieldset != "train" and not a.heldout:
        raise SystemExit("held-out field sets are for the frozen pre-registered evaluation only (--heldout)")
    if a.tune and a.fieldset != "train":
        raise SystemExit("tuning only on the training population")
    p = check_seed(a.seed, allow_confirm=a.heldout)
    jobs = [(a.fieldset, f, a.seed, t, a.tune, a.temp, a.lam) for f in FIELDSETS[a.fieldset] for t in range(a.blocks)]
    rows = []
    with Pool(a.workers, initializer=_init, initargs=(a.tables,)) as pool:
        for r in pool.imap_unordered(one, jobs):
            rows += r
    names = list(variants(a.tune, a.temp, a.lam))
    for x in rows:
        x["seen_band"] = next(f"{lo}-{hi}" for lo, hi in ((0, 10), (10, 30), (30, 60), (60, 10**9)) if lo <= x["seen"] < hi)
    tab = Tables.load(a.tables)
    res = {"seed": a.seed, "seed_purpose": p, "fieldset": a.fieldset, "blocks": a.blocks, "tune": a.tune,
           "temp": a.temp, "lam": a.lam, "tables_meta": {k: v for k, v in tab.meta.items() if k != "train_fields"},
           "provenance": provenance(CURRENT), "all": summary(rows, names),
           "heldout_types_only": summary([x for x in rows if x["heldout_type"]], names),
           "by_field": by(rows, "field", names), "by_opponent": by(rows, "opp", names),
           "by_street": by(rows, "street", names), "by_truth": by(rows, "truth", names),
           "by_hands_seen": by(rows, "seen_band", names),
           "note": "loss = mean -log p(true holding), nats; by_* = arm minus uniform (negative = better)"}
    best = sorted(res["all"]["loss"].items(), key=lambda kv: kv[1])[:8]
    print(json.dumps({"n": len(rows), "best": best, "minus_U": {k: v for k, v in res["all"]["minus_U"].items()
                                                                 if k in dict(best) or k == "C"}}, indent=1))
    json.dump(res, open(a.out, "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
