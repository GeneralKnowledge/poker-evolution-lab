"""Prediction bench v0 for M3 "Reads players" (stage 0 of the opponent-modelling track).

Scores beliefs about opponents' hidden holdings against the truth the simulator knows. The truth is read
from the history for scoring only; it never reaches an agent. Predictions are made at every post-flop decision
of the agent in slot 0 (here the Level 1 reference wrapped with receipts), for every opponent still in the
hand, from that agent's point of view (its own cards and the board are dead).

Models (v0):
  uniform   every live combo equally likely (the floor any model must beat)
  widths    the reference's own belief, read from its receipt: the top `width` share of combos by preflop
            strength (poker.strategy.ranges.combos_by_strength), live combos only, holding 1 - EPS of the mass;
            EPS spread over every live combo. EPS = 0.01 is fixed here, before any result (finding G7: without a
            floor, a hand outside the range would score infinite log loss).
            The post-flop "keep" narrowing is sampled inside the agent and has no closed form; v0 leaves it out
            and says so.

Metrics: mean log loss in nats (lower is better) per model; the widths model's gain over uniform with a 95%
interval over tournament blocks; coverage = how often the true hand is inside the range, by width bucket,
against the nominal 1 - EPS (a calibration check for a set-valued belief).

Every prediction is written with its inputs before scoring (one JSON line each) and the file's sha256 is
recorded, so predictions cannot be changed after the truth is seen.

    PYTHONPATH=. python research/predict_bench.py --seed 48 --blocks 20 --fields weak_mixed competent \
        --pred /home/user/dis/bench_48.jsonl.gz --out results/predict_bench_v0_48.json
"""
from __future__ import annotations

import argparse
import functools
import gzip
import hashlib
import json
import math
import sys
import time
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.evaluation.metrics import mean_ci  # noqa: E402
from poker.strategy.ranges import combos_by_strength  # noqa: E402
from research.level1_fields import FIELDS  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive, play_tournament  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from sng.situations import history_decisions  # noqa: E402
from tournaments.opponents import make  # noqa: E402

EPS = 0.01
BUCKETS = [(0.0, 0.15), (0.15, 0.3), (0.3, 0.5), (0.5, 0.8), (0.8, 1.01)]


@functools.lru_cache(maxsize=1)
def ranked():
    combos = combos_by_strength()
    return combos, {frozenset(c): i for i, c in enumerate(combos)}


def score(width: float, dead: set, truth) -> dict:
    """Log loss of uniform and widths models for the true combo; whether it is inside the range."""
    combos, rank = ranked()
    k = max(10, min(len(combos), int(width * len(combos))))  # same cut as sample_from_range
    live_in = sum(1 for c in combos[:k] if c[0] not in dead and c[1] not in dead)
    live = sum(1 for c in combos if c[0] not in dead and c[1] not in dead)
    inside = rank[frozenset(truth)] < k
    p = EPS / live + ((1 - EPS) / live_in if inside and live_in else 0.0)
    return {"ll_uniform": math.log(live), "ll_widths": -math.log(p), "inside": inside, "live": live,
            "live_in": live_in}


def one(job):
    spec, field, seed, t = job
    cfg = PRESETS["standard"]
    n = cfg.entrants
    lineup = [f"receipt:{spec}"] + FIELDS[field]
    preds = []
    for r in range(n):
        agents = [make(s, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, s in enumerate(lineup)]
        h = play_tournament(agents, seating_for(r, n), cfg, seed, t, r)
        rec = agents[0].receipts
        hands = {hd["h"]: hd for hd in h["hands"]}
        mine = [(hh, k, obs) for hh, k, e, obs, _sit in history_decisions(h) if e == 0]
        assert len(mine) == len(rec), "receipts must match the history (receipts_check R2)"
        for (hh, k, obs), rc in zip(mine, rec):
            widths = rc["why"].get("widths") if obs.street > 0 else None
            if not widths:
                continue
            opp = [s for s in range(obs.n_players) if s != obs.seat and obs.active[s]]
            if len(opp) != len(widths):
                continue
            dead = set(obs.hole) | set(obs.board)
            hd = hands[hh]
            for s, w in zip(opp, widths):
                truth = hd["hole"][s]  # scoring only
                preds.append({"field": field, "t": t, "r": r, "h": hh, "k": k, "street": obs.street,
                              "opp_entrant": hd["entrants"][s], "width": w, "n_opp": len(opp),
                              **score(w, dead, truth)})
    return preds


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default="e1b_hu")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=20)
    ap.add_argument("--fields", nargs="+", default=list(FIELDS))
    ap.add_argument("--pred", required=True, help="predictions file (.jsonl.gz), written before scoring")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    check_seed(a.seed)
    jobs = [(a.spec, f, a.seed, t) for f in a.fields for t in range(a.blocks)]
    allp = []
    with Pool(4) as p:
        for preds in p.imap(one, jobs):
            allp += preds
    with gzip.open(a.pred, "wt") as fh:
        for x in allp:
            fh.write(json.dumps(x, sort_keys=True) + "\n")
    sha = hashlib.sha256(open(a.pred, "rb").read()).hexdigest()
    res = {"seed": a.seed, "blocks": a.blocks, "spec": a.spec, "eps": EPS, "predictions": len(allp),
           "pred_file": a.pred, "pred_sha256": sha, "written": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "fields": {}}
    for field in a.fields + ["all"]:
        P = [x for x in allp if field == "all" or x["field"] == field]
        if not P:
            continue
        blk = {}
        for x in P:
            b = blk.setdefault(x["t"], [0.0, 0.0, 0])
            b[0] += x["ll_uniform"]
            b[1] += x["ll_widths"]
            b[2] += 1
        m, lo, hi = mean_ci([(b[0] - b[1]) / b[2] for b in blk.values()])
        cov = {}
        for lo_w, hi_w in BUCKETS:
            q = [x for x in P if lo_w <= x["width"] < hi_w]
            if q:
                cov[f"{lo_w}-{hi_w}"] = {"n": len(q), "inside": round(sum(x["inside"] for x in q) / len(q), 3),
                                         "nominal": 1 - EPS}
        lu = sum(x["ll_uniform"] for x in P) / len(P)
        lw = sum(x["ll_widths"] for x in P) / len(P)
        res["fields"][field] = {"n": len(P), "ll_uniform": round(lu, 4), "ll_widths": round(lw, 4),
                                "gain_vs_uniform": {"mean": round(m, 4), "ci95": [round(lo, 4), round(hi, 4)],
                                                    "relative": round(1 - lw / lu, 4)},
                                "coverage": cov}
        print(field, json.dumps(res["fields"][field]))
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
