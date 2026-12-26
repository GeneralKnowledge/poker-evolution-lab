"""Collect and fit the W4 learned population likelihood table, and check it offline (stage 1).

    python research/w4_learned_fit.py collect --seed 388 --blocks 10 --out /home/user/w1/learn/388.jsonl.gz
    python research/w4_learned_fit.py fit --data A.jsonl.gz[,B...] --out poker/agents/data/w4_learned_v0.json
    python research/w4_learned_fit.py check --table T.json --data HELDOUT.jsonl.gz

Data rows: one per opponent decision (never the hero's): field, program spec, context, action class, hand bucket,
and the true hand; L1.1 is the hero, as in the audit. Training seeds are disjoint from the audit seed 387.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import multiprocessing as mp
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sng.engine as engine  # noqa: E402
from poker.agents.w4_fair import _legal  # noqa: E402
from poker.agents.w4_learned import ACTS, Table, action_class, context, hand_bucket  # noqa: E402
from poker.strategy.equity import preflop_percentile_table  # noqa: E402
from research.w1_play import W1_FIELDS  # noqa: E402
from research.w4_fields import ALL_FIELDS  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402

FIELDS = [f for f in W1_FIELDS if f != "t1"]


class Rec:
    def __init__(self, inner, spec, field, rows):
        self.inner, self.spec, self.field, self.rows = inner, spec, field, rows

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def act(self, obs):
        a = self.inner.act(obs)
        self.rows.append({"field": self.field, "spec": self.spec, "ctx": context(obs),
                          "act": action_class(obs, _legal(obs, a)), "b": hand_bucket(obs.hole, list(obs.board)),
                          "hole": list(obs.hole), "board": list(obs.board), "street": obs.street})
        return a


def _job(args):
    field, seed, t = args
    preflop_percentile_table()
    cfg = PRESETS["standard"]
    lineup = ["e1b_hu_sc"] + ALL_FIELDS[field]
    rows = []
    for r in range(cfg.entrants):
        agents = [make(spec, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, spec in enumerate(lineup)]
        for e in range(1, len(agents)):
            agents[e] = Rec(agents[e], lineup[e], field, rows)
        engine.play_tournament(agents, seating_for(r, cfg.entrants), cfg, seed, t, r)
    return rows


def collect(a):
    check_seed(a.seed)
    jobs = [(f, a.seed, t) for t in range(a.blocks) for f in (a.fields.split(",") if a.fields else FIELDS)]
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    n = 0
    with gzip.open(a.out, "wt") as fh, mp.get_context("fork").Pool(a.workers) as pool:
        for rows in pool.imap_unordered(_job, jobs):
            for r in rows:
                fh.write(json.dumps(r, separators=(",", ":")) + "\n")
            n += len(rows)
    print(a.out, n, "opponent decisions")


def _rows(paths):
    for p in paths.split(","):
        for x in gzip.open(p, "rt"):
            yield json.loads(x)


def fit(a):
    counts = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: defaultdict(int))))
    n = 0
    for r in _rows(a.data):
        for pop in (r["field"], "pooled"):
            counts[pop][r["ctx"]][r["b"]][r["act"]] += 1
        n += 1
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump({"version": "w4-learned/0", "data": a.data, "rows": n, "counts": counts}, open(a.out, "w"))
    print(a.out, n, "rows")


def check(a):
    """Offline: log loss of held-out actions (nats/decision) under the learned table with the true hand bucket,
    vs the same table without hand information (context only), per field, for the per-field and pooled tables.
    The difference is how much the learned likelihood says about the hand. Then the information it gives about
    the TRUE hand: mean log posterior gain of the true combo over uniform after the whole hand (bits)."""
    T = Table(json.load(open(a.table))["counts"])
    P = Table(json.load(open(a.pooled_table))["counts"]) if a.pooled_table else T
    agg = defaultdict(lambda: [0, 0.0, 0.0, 0.0, 0.0])
    for r in _rows(a.data):
        for pop, tag, TT in ((r["field"], "field", T), ("pooled", "pooled", P)):
            with_h = -math.log(TT.prob(pop, r["ctx"], r["b"], r["act"]))
            cc = TT.c.get(pop, {}).get(r["ctx"], {})
            tot = defaultdict(int)
            for b in cc.values():
                for k, v in b.items():
                    tot[k] += v
            S = sum(tot.values())
            ctx_only = -math.log((tot.get(r["act"], 0) + 0.5) / (S + 0.5 * len(ACTS))) if S else math.log(len(ACTS))
            g = agg[(r["field"], tag, "post" if r["street"] else "pre")]
            g[0] += 1
            g[1] += with_h
            g[2] += ctx_only
    out = {}
    for (f, tag, st), (n, w, c, *_rest) in sorted(agg.items()):
        out[f"{f}/{tag}/{st}"] = {"n": n, "nats_with_hand": round(w / n, 4), "nats_context_only": round(c / n, 4),
                                  "hand_info_nats": round((c - w) / n, 4)}
        print(f"{f:14s} {tag:6s} {st:4s} n={n:6d} ctx-only {c / n:.3f}  with hand {w / n:.3f}  gain {(c - w) / n:+.3f}")
    if a.out:
        json.dump(out, open(a.out, "w"), indent=1)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--seed", type=int, required=True)
    c.add_argument("--blocks", type=int, default=10)
    c.add_argument("--workers", type=int, default=4)
    c.add_argument("--fields", help="default: the 9 Level 1 fields")
    c.add_argument("--out", required=True)
    f = sub.add_parser("fit")
    f.add_argument("--data", required=True)
    f.add_argument("--out", required=True)
    k = sub.add_parser("check")
    k.add_argument("--table", required=True)
    k.add_argument("--data", required=True)
    k.add_argument("--out")
    k.add_argument("--pooled-table", help="take the pooled table from here (e.g. v0 fitted on familiar fields)")
    a = ap.parse_args()
    {"collect": collect, "fit": fit, "check": check}[a.cmd](a)


if __name__ == "__main__":
    main()
