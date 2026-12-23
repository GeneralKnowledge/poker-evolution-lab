"""Weighted-range v2: fit the action-likelihood tables on the TRAINING population only.

Training population (fitting and tuning; never scored as held-out):
  the nine Level 1 fields, m5 adv_changers and adv_changers_fixed (switcher, tilt, drifter, feeder).
Held-out opponent types (never played here): human (m7), adv:sizer, adv:randomiser, adv:adapter, adv:mistake.

Every opponent (slots 1-5) is wrapped by a recorder that logs the public context of each of its actions, the
strength decile and draw kind of its TRUE hand (simulator truth, fitting only) and the action. Its style band is
its counted VPIP before that hand (public), as the observer would count it.

    PYTHONPATH=. python research/range_v2_fit.py --seeds 78 79 --blocks 10 --out results/range_v2_tables.json
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.agents.opponent_model import PRIORS  # noqa: E402
from poker.reads.ranges import board_strength, combos  # noqa: E402
from poker.reads.ranges_v2 import ACTS, MIN_STYLE_HANDS, add_count, context, draw_kind, new_counts, vpip_band  # noqa: E402
from poker.reference import CURRENT, provenance  # noqa: E402
from research.level1_fields import FIELDS as L1  # noqa: E402
from research.m5_fields import FIELDS_M5  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive, play_tournament  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402

TRAIN_FIELDS = {**L1, "adv_changers": FIELDS_M5["adv_changers"], "adv_changers_fixed": FIELDS_M5["adv_changers_fixed"]}
HELDOUT_TYPES = ("human", "adv:sizer", "adv:randomiser", "adv:adapter", "adv:mistake")
assert not any(s.split(",")[0] in HELDOUT_TYPES for f in TRAIN_FIELDS.values() for s in f)
VPIP_PRIOR = PRIORS["vpip"]


class Rec:
    def __init__(self, inner, log):
        self.__dict__.update(inner=inner, log=log)

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def __setattr__(self, k, v):
        if k in ("inner", "log"):
            self.__dict__[k] = v
        else:
            setattr(self.inner, k, v)

    def new_hand(self, seat, n):
        self.inner.new_hand(seat, n)

    def end_hand(self, res):
        self.inner.end_hand(res)

    def explain(self):
        return self.inner.explain()

    def act(self, obs):
        a = self.inner.act(obs)
        self.log.append((obs, a.kind))
        return a


def one(job):
    seed, field, t = job
    cfg = PRESETS["standard"]
    n = cfg.entrants
    counts = new_counts()
    rows = 0
    for r in range(n):
        lineup = [CURRENT] + TRAIN_FIELDS[field]
        agents = [make(s, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, s in enumerate(lineup)]
        logs = {e: [] for e in range(1, n)}
        for e in range(1, n):
            agents[e] = Rec(agents[e], logs[e])
        play_tournament(agents, seating_for(r, n), cfg, seed, t, r)
        for e, log in logs.items():
            vp_hits, hands, last_hand, did = 0.0, 0, None, False
            for obs, kind in log:
                hno = obs.tournament["hand_no"]
                if hno != last_hand:  # a new hand of this player: close the previous one
                    if last_hand is not None:
                        hands += 1
                        vp_hits += did
                    last_hand, did = hno, False
                est = (vp_hits + VPIP_PRIOR[0] * VPIP_PRIOR[1]) / (hands + VPIP_PRIOR[1])
                style = vpip_band(est) if hands >= MIN_STYLE_HANDS else -1
                ev = obs.street_events()
                raises = sum(1 for x in ev if x.kind == "r")
                start = obs.start_stacks or obs.stacks
                ctx = context(obs.street, obs.to_call, raises, obs.position(), start[obs.seat] / max(1, obs.bb),
                              obs.pot)
                board = tuple(obs.board)
                if obs.street == 0:
                    pct = next(p for h, p in combos() if set(h) == set(obs.hole))
                    sb, dr = min(9, int(pct * 10)), 0
                    if kind in ("c", "r") and obs.to_call > 0 or kind == "r":
                        did = True
                else:
                    st = board_strength(board, frozenset(board))
                    i = next(k for k, (h, _) in enumerate(combos()) if set(h) == set(obs.hole))
                    sb, dr = min(9, int(st[i] * 10)), draw_kind(obs.hole, board)
                if kind in ACTS:
                    add_count(counts, ctx, sb, dr, style, kind)
                    rows += 1
    return dict(counts), rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", required=True)
    ap.add_argument("--blocks", type=int, default=10)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    for s in a.seeds:
        check_seed(s)
    jobs = [(s, f, t) for s in a.seeds for f in TRAIN_FIELDS for t in range(a.blocks)]
    tot = defaultdict(lambda: [0, 0, 0])
    nrows = 0
    with Pool(a.workers) as p:
        for c, rows in p.imap_unordered(one, jobs):
            nrows += rows
            for k, v in c.items():
                for j in range(3):
                    tot[k][j] += v[j]
    meta = {"seeds": a.seeds, "blocks": a.blocks, "train_fields": TRAIN_FIELDS, "heldout_types": HELDOUT_TYPES,
            "rows": nrows, "observer_slot0": CURRENT, "provenance": provenance(CURRENT)}
    json.dump({"counts": dict(tot), "temp": 1.0, "lam": 0.5, "meta": meta}, open(a.out, "w"))
    print(json.dumps({"rows": nrows, "cells": len(tot)}))


if __name__ == "__main__":
    main()
