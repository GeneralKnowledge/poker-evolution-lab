"""Investigation 3: does bet size reveal the hand across ALL bets, not just bets that reach showdown?

Every post-flop bet (first bet of a street, to_call = 0) by the agent under study, in self-play where every hole
card is known. For each bet:
  size bucket      small < 0.6 pot, medium 0.6-0.9, big > 0.9
  hand now         'air' = high card with no flush draw and no open-ended straight draw on the current board;
                   'draw' = high card with such a draw; 'pair' = one pair; 'strong' = two pair or better
  true equity      against the actual holdings still in the hand (exact over the missing board cards)
  bluff            two definitions, both reported: (A) air or draw (made hand is high card);
                   (B) true equity < 0.30 against the actual holdings
  outcome          all fold / reached showdown / other (folded later on another street)

Per bucket: all bets, bluff share (A, B), the share that reached showdown, and the bluff share inside the
showdown subset. Bluffs that win at once never reach showdown, so the showdown-only figure is biased toward
value; this table shows by how much. Also the information a size reader gets: P(bluff | bucket) against the
overall bluff rate.
"""
from __future__ import annotations

import gzip
import json
import multiprocessing as mp
import os
import random
from collections import defaultdict

from poker.reads.regime import made_class
from sng.engine import derive

from .common import BOARD_N, boot_ci, mean, r4, true_equity

RANKS = "23456789TJQKA"


def _draw(hole, board) -> bool:
    cards = list(hole) + list(board)
    suits = defaultdict(int)
    for c in cards:
        suits[c[1]] += 1
    if len(board) < 5 and max(suits.values()) == 4:
        return True
    if len(board) >= 5:
        return False
    r = {RANKS.index(c[0]) for c in cards}
    if 12 in r:
        r.add(-1)
    for lo in range(-1, 9):
        run = {lo, lo + 1, lo + 2, lo + 3}
        if run <= r and lo - 1 not in r and lo + 4 not in r and lo + 4 <= 12 and lo >= 0:
            return True
    return False


def _bucket(frac):
    return "small" if frac < 0.6 else "medium" if frac <= 0.9 else "big"


def _rows(args):
    line, specs = args
    rec = json.loads(line)
    hands = {hd["h"]: hd for hd in rec["history"]["hands"]}
    rng = random.Random(derive("p7-inv-sizing/1", rec["seed"], rec["t"], rec["rotation"]))
    out = []
    for d in rec["decisions"]:
        if rec["lineup"][d["e"]] not in specs or d["street"] == 0 or d["to_call"] != 0 or d["action"][0] != "r":
            continue
        hd = hands[d["h"]]
        seat = d["seat"]
        board = hd["board"][:BOARD_N[d["street"]]]
        hole = hd["hole"][seat]
        folded = {a[1] for a in hd["actions"][:d["k"]] if a[2] == "f"}
        opps = [i for i in range(len(hd["seats"])) if i != seat and i not in folded]
        mc = made_class(hole, board)
        kind = "strong" if mc == "strong" else "pair" if mc == "medium" else ("draw" if _draw(hole, board) else "air")
        c = true_equity([hole] + [hd["hole"][i] for i in opps], board, 0, 4000, rng)
        later = hd["actions"][d["k"] + 1:]
        all_fold = all(any(a[1] == o and a[2] == "f" for a in later) for o in opps) and hd["payoffs"][seat] > 0 \
            and not hd["showdown"][seat]
        out.append({"cluster": (rec["t"], rec["rotation"]), "street": d["street"],
                    "bucket": _bucket(d["action"][1] / max(1, d["pot"])), "kind": kind, "eq": c,
                    "bluff_a": kind in ("air", "draw"), "bluff_b": c < 0.30,
                    "showdown": bool(hd["showdown"][seat]), "all_fold": all_fold, "n_opp": len(opps)})
    return out


def collect(run_dir: str, specs: list[str], workers: int = 4) -> tuple[list, int]:
    with gzip.open(os.path.join(run_dir, "records.jsonl.gz"), "rt") as f:
        lines = f.readlines()
    with mp.get_context("fork").Pool(workers) as pool:
        res = pool.map(_rows, [(ln, specs) for ln in lines], chunksize=4)
    return [r for rs in res for r in rs], len(lines)


def analyse(rows: list, n_tournaments: int) -> dict:
    def stats(rs):
        cl = defaultdict(list)
        for r in rs:
            cl[r["cluster"]].append(r)
        sd = [r for r in rs if r["showdown"]]
        bl = [r for r in rs if r["bluff_a"]]
        return {"bets": len(rs), "bluff_A": r4(mean(r["bluff_a"] for r in rs)),
                "bluff_A_ci": boot_ci(cl, lambda x: mean(r["bluff_a"] for r in x)),
                "bluff_B": r4(mean(r["bluff_b"] for r in rs)), "mean_true_equity": r4(mean(r["eq"] for r in rs)),
                "kinds": {k: r4(mean(r["kind"] == k for r in rs)) for k in ("air", "draw", "pair", "strong")},
                "reached_showdown": r4(mean(r["showdown"] for r in rs)), "won_at_once": r4(mean(r["all_fold"] for r in rs)),
                "showdown_n": len(sd), "showdown_bluff_A": r4(mean(r["bluff_a"] for r in sd)),
                "showdown_bluff_B": r4(mean(r["bluff_b"] for r in sd)),
                "bluffs_reaching_showdown": r4(mean(r["showdown"] for r in bl)),
                "value_reaching_showdown": r4(mean(r["showdown"] for r in rs if not r["bluff_a"]))}
    out = {"tournaments": n_tournaments, "all": stats(rows), "by_bucket": {}, "by_street_bucket": {}}
    for b in ("small", "medium", "big"):
        rs = [r for r in rows if r["bucket"] == b]
        if rs:
            out["by_bucket"][b] = stats(rs)
        for st, nm in ((1, "flop"), (2, "turn"), (3, "river")):
            rr = [r for r in rs if r["street"] == st]
            if len(rr) >= 20:
                out["by_street_bucket"][f"{nm} {b}"] = stats(rr)
    return out
