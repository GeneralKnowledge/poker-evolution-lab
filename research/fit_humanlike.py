"""Fit the M7 human-like opponent from real hand histories (basic version).

Data: the Pluribus hands of the PHH dataset (uoftcprg/phh-dataset, data/pluribus; 10,000 six-max no-limit
hands, 100 bb, professional human players against the Pluribus bot; every hole card is recorded). Only the
humans' actions are used; Pluribus's own seat is skipped. The model is a table of counts:

  key   (street, facing a bet or not, hand-strength quintile)
  value counts of fold / call-or-check / raise-or-bet, and of raise sizes in pot-fraction buckets

Hand strength: pre-flop starting-hand percentile; post-flop made-hand percentile on the board (the same
measure as poker.reads.ranges). Hands are split by hand number: even = fit, odd = held out; the held-out log
loss is reported against a uniform and a strength-blind baseline. Laplace smoothing (+1) everywhere.

Split by PLAYER first (user, 21 Dec 20:49): players whose sha256(name) starts with 0-4 are held out entirely
(rule fixed before looking at results: MrBlonde, MrBrown, ORen, Gogo); the model is fitted on the even hands of
the other players. Reported: log loss on the held-out players (unseen people: the M7 question) and on the odd
hands of the fitted players (seen people, for comparison).

Data provenance: historical human play (cash game, deep stacks), not SNG play; this is stated with every result
that uses the model. Licence: see the dataset's own terms; only counts are stored here, no hands.

    python research/fit_humanlike.py /tmp/phh-src/full --out results/humanlike_pluribus_pros.json
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import math
import sys
import tomllib
from collections import defaultdict

sys.path.insert(0, ".")
from poker.reads.ranges import board_strength, combos  # noqa: E402
from poker.strategy.equity import preflop_rank  # noqa: E402

SIZE_BINS = [(0, 0.4, "0.33"), (0.4, 0.6, "0.5"), (0.6, 0.85, "0.75"), (0.85, 1.3, "1.0"), (1.3, 1e9, "2.0")]
ACTS = ("f", "c", "r")


def strength(hole, board) -> float:
    if not board:
        return preflop_rank(hole)
    st = board_strength(tuple(board), frozenset(board))
    idx = next(i for i, (h, _) in enumerate(combos()) if set(h) == set(hole))
    return st.get(idx, 0.5)


def key(street, facing, s) -> str:
    return f"{street}|{int(facing)}|{min(4, int(s * 5))}"


def parse(path):
    """Yield (hand number, street, facing, strength, action, size fraction) for every human action."""
    h = tomllib.loads(open(path, encoding="utf-8").read())
    if h.get("variant") != "NT":
        return
    names = h["players"]
    n = len(names)
    bets = list(h["blinds_or_straddles"]) + [0] * (n - len(h["blinds_or_straddles"]))
    pot, street, board, hole = 0, 0, [], [None] * n
    for a in h["actions"]:
        t = a.split()
        if t[0] == "d":
            if t[1] == "dh":
                k = int(t[2][1:]) - 1
                hole[k] = [t[3][i:i + 2] for i in range(0, len(t[3]), 2)]
            elif t[1] == "db":
                board += [t[2][i:i + 2] for i in range(0, len(t[2]), 2)]
                street += 1
                pot += sum(bets)
                bets = [0] * n
            continue
        k = int(t[0][1:]) - 1
        if t[1] == "sm":
            continue
        to_call = max(bets) - bets[k]
        human = names[k] != "Pluribus" and hole[k] is not None and "?" not in "".join(hole[k])
        s = strength(hole[k], board) if human else None
        if t[1] == "f":
            act, frac = "f", None
        elif t[1] == "cc":
            act, frac = "c", None
            bets[k] = max(bets)
        elif t[1] == "cbr":
            amt = int(float(t[2]))
            base = pot + sum(bets) + to_call
            frac = (amt - bets[k] - to_call) / max(1, base)
            act = "r"
            bets[k] = amt
        else:
            continue
        if human:
            yield h.get("hand", 0), names[k], street, to_call > 0, s, act, frac


def held_out(name: str) -> bool:
    return hashlib.sha256(name.encode()).hexdigest()[0] in "01234"


def size_bin(f):
    return next(lab for lo, hi, lab in SIZE_BINS if lo <= f < hi)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    files = sorted(glob.glob(f"{a.root}/data/pluribus/**/*.phh", recursive=True))
    fit = defaultdict(lambda: {"acts": {x: 1 for x in ACTS}, "sizes": {lab: 1 for *_, lab in SIZE_BINS}})
    held, seen = [], []
    blind = defaultdict(lambda: {x: 1 for x in ACTS})
    n_fit = 0
    for f in files:
        for hand, name, street, facing, s, act, frac in parse(f):
            kk = key(street, facing, s)
            if held_out(name):
                held.append((kk, f"{street}|{int(facing)}", facing, act))
            elif hand % 2 == 0:
                fit[kk]["acts"][act] += 1
                blind[f"{street}|{int(facing)}"][act] += 1
                if act == "r" and frac is not None:
                    fit[kk]["sizes"][size_bin(frac)] += 1
                n_fit += 1
            else:
                seen.append((kk, f"{street}|{int(facing)}", facing, act))
    def ll(table, k, act, facing):
        c = table[k]["acts"] if "acts" in table[k] else table[k]
        legal = ACTS if facing else ("c", "r")
        z = sum(c[x] for x in legal)
        return -math.log(c[act] / z) if act in legal else float("nan")
    def score(rows_in):
        rows = [(ll(fit, k, act, fc), ll(blind, kb, act, fc), math.log(3 if fc else 2)) for k, kb, fc, act in rows_in
                if act in (ACTS if fc else ("c", "r"))]
        n = len(rows)
        return {"actions": n, "model": round(sum(r[0] for r in rows) / n, 4),
                "strength_blind": round(sum(r[1] for r in rows) / n, 4), "uniform": round(sum(r[2] for r in rows) / n, 4)}
    res = {"source": "PHH dataset, data/pluribus (humans only)", "files": len(files), "fit_actions": n_fit,
           "heldout_players": sorted({n for n in ("MrBlue", "MrOrange", "Bill", "MrPink", "Eddie", "MrWhite", "MrBlonde",
                                                  "Budd", "Joe", "MrBrown", "Hattori", "ORen", "Gogo") if held_out(n)}),
           "heldout_logloss_unseen_players": score(held), "heldout_logloss_seen_players_odd_hands": score(seen),
           "provenance": "historical human cash-game play, 100 bb six-max; not SNG play",
           "size_bins": [lab for *_, lab in SIZE_BINS], "table": {k: v for k, v in fit.items()}}
    print(json.dumps({k: res[k] for k in ("files", "fit_actions", "heldout_players", "heldout_logloss_unseen_players",
                                          "heldout_logloss_seen_players_odd_hands")}))
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
