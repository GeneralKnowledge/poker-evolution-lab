"""E1-B attack test (experiments/e1b_attack_prereg.md).

1. Paired bb/100: E1-B (`e1b:conf,0.4`) vs frozen E1-A, each in slot 0 against five copies of one
   frozen profile (same decks, seats, 300-hand sessions = run_match chunk 50).
2. Diagnostics (same seeds, own loop): every post-flop decision facing a bet from a profile player,
   with the bettor's intent tag (bluff or value), the action, and for E1-B its competence weight w and
   the bettor's showdown-count confidence. Gives fold rate vs bluffs / vs value bets, the recognition
   curve of w over the session, and how much extra margin was applied before 10 showdown observations.
EV lost on wrong folds comes from research/disagree.py --actor e1b:conf,0.4 --refs e1a=mathematical.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.agents.base import Agent  # noqa: E402
from poker.environment.actions import FOLD  # noqa: E402
from poker.environment.game import play_hand  # noqa: E402
from tournaments.opponents import make  # noqa: E402
from tournaments.runner import deck_for, paired_diff, run_match  # noqa: E402
from tournaments.seating import rotations  # noqa: E402

PROFILES = ["value", "bluffer", "aggbal", "station", "switch"]
ARMS = {"E1-B": "e1b:conf,0.4", "E1-A": "mathematical"}
SESSION = 50  # decks per session (x6 rotations = 300 hands), as run_match chunk=50
BUCKETS = [(0, 50), (50, 100), (100, 200), (200, 300)]


class Probe(Agent):
    def __init__(self, inner, table):
        self.inner, self.table = inner, table
        self.rng = inner.rng
        self.hand = 0
        self.rows = []

    def new_hand(self, seat, n):
        self.seat = seat
        self.inner.new_hand(seat, n)

    def end_hand(self, result):
        self.inner.end_hand(result)
        self.hand += 1

    def act(self, obs):
        bet_seats = [e.seat for e in obs.history if e.street == obs.street and e.kind == "r" and e.seat != obs.seat]
        w = conf = None
        if obs.street > 0 and obs.to_call > 0 and bet_seats:
            if hasattr(self.inner, "competent_weight"):
                w = self.inner.competent_weight(obs)
            ps = self.inner.model.get(obs.players[bet_seats[-1]])
            conf = ps.stats["wtsd"].chances
        a = self.inner.act(obs)
        if obs.street > 0 and obs.to_call > 0 and bet_seats:
            bettor = self.table[bet_seats[-1]]
            self.rows.append({"hand": self.hand, "bluff": bool(getattr(bettor, "last_bet_bluff", False)),
                              "fold": a.kind == FOLD, "w": w, "wtsd_obs": conf,
                              "extra": self.inner.last.get("e1b_extra_margin")})
        return a


def diag_job(args):
    prof, arm, seed, start = args
    from poker.strategy.equity import preflop_percentile_table
    preflop_percentile_table()
    lineup = [ARMS[arm]] + [f"profile:{prof}"] * 5
    agents = [make(name, seed * 7919 + i * 104729 + start) for i, name in enumerate(lineup)]
    probe = Probe(agents[0], None)
    names = [f"P{i + 1}" for i in range(6)]
    for k in range(start, start + SESSION):
        deck = deck_for(seed, k)
        for i, ag in enumerate(agents):
            ag.rng.seed(seed * 1_000_003 + k * 31 + i)
        for rot in rotations(6):
            seated = [probe if a == 0 else agents[a] for a in rot]
            probe.table = seated
            play_hand(seated, deck, players=[names[a] for a in rot])
    return prof, arm, probe.rows


def rate(rows, cond):
    sub = [r for r in rows if cond(r)]
    return {"n": len(sub), "fold_rate": sum(r["fold"] for r in sub) / len(sub) if sub else None}


def pool(cells):
    m = sum(c["mean"] for c in cells) / len(cells)
    se = math.sqrt(sum(c["se"] ** 2 for c in cells)) / len(cells)
    return {"mean": m, "se": se, "ci95": [m - 1.96 * se, m + 1.96 * se], "z": m / se if se else 0.0}


def holm(pvals, alpha=0.05):
    order = sorted(pvals, key=pvals.get)
    out, stop = {}, False
    for i, k in enumerate(order):
        ok = not stop and pvals[k] <= alpha / (len(order) - i)
        stop = stop or not ok
        out[k] = ok
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", required=True)
    ap.add_argument("--decks", type=int, default=400)
    ap.add_argument("--diag-decks", type=int, default=200)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from experience.seeds import purpose_of_seed
    for s in a.seeds:
        assert purpose_of_seed(s) in ("monitor", "confirm"), s
    cells = defaultdict(list)
    for prof in PROFILES:
        for s in a.seeds:
            opp = [f"profile:{prof}"] * 5
            mb = run_match([ARMS["E1-B"]] + opp, a.decks, s, workers=4, chunk=SESSION)
            ma = run_match([ARMS["E1-A"]] + opp, a.decks, s, workers=4, chunk=SESSION)
            d = paired_diff(mb, ma)
            c = {"seed": s, "mean": d["diff_bb_per_100"], "se": (d["ci95"][1] - d["ci95"][0]) / 3.92,
                 "e1b_bb100": mb["agents"][0]["allin_adj_bb_per_100"], "e1a_bb100": ma["agents"][0]["allin_adj_bb_per_100"]}
            cells[prof].append(c)
            print(f"{prof:8s} s{s} E1-B - E1-A {c['mean']:+7.1f} +/- {1.96 * c['se']:.1f}  "
                  f"(E1-B {c['e1b_bb100']:+.0f}, E1-A {c['e1a_bb100']:+.0f})", flush=True)
    summary = {p: pool(v) for p, v in cells.items()}
    sig = holm({p: math.erfc(abs(v["z"]) / math.sqrt(2)) for p, v in summary.items()})
    for p, v in summary.items():
        v["holm_sig"] = sig[p]
        print(f"{p:8s} pooled {v['mean']:+.1f} [{v['ci95'][0]:+.1f}, {v['ci95'][1]:+.1f}] holm={sig[p]}", flush=True)
    loss = [p for p, v in summary.items() if v["holm_sig"] and v["mean"] < 0]
    blf = summary["bluffer"]
    verdict = ("E1-B SURVIVES" if not loss and blf["ci95"][0] > -25 else
               "E1-B EXPLOITED" if "bluffer" in loss else "NOT DEMONSTRATED")
    print("verdict:", verdict, "losses:", loss, flush=True)

    jobs = [(p, arm, s, st) for p in PROFILES for arm in ARMS for s in a.seeds
            for st in range(0, a.diag_decks, SESSION)]
    rows = defaultdict(list)
    with Pool(4) as pool_:
        for prof, arm, r in pool_.imap_unordered(diag_job, jobs):
            rows[(prof, arm)] += r
    diag = {}
    for (prof, arm), rr in rows.items():
        x = {"vs_bluff": rate(rr, lambda r: r["bluff"]), "vs_value": rate(rr, lambda r: not r["bluff"])}
        if arm == "E1-B":
            x["w_by_hand"] = {f"{lo}-{hi}": (sum(r["w"] for r in rr if lo <= r["hand"] < hi) /
                                            max(1, sum(1 for r in rr if lo <= r["hand"] < hi)))
                              for lo, hi in BUCKETS}
            tot = sum(r["extra"] or 0 for r in rr)
            early = sum(r["extra"] or 0 for r in rr if (r["wtsd_obs"] or 0) < 10)
            x["extra_margin_before_10_showdown_obs_share"] = early / tot if tot else None
        diag.setdefault(prof, {})[arm] = x
        print(prof, arm, json.dumps(x), flush=True)
    json.dump({"seeds": a.seeds, "decks": a.decks, "cells": cells, "summary": summary, "verdict": verdict,
               "holm_losses": loss, "diagnostics": diag}, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
