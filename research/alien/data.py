"""Discovery data for the alien track: every decision of every seat in recorded self-play (selfplay.record), flattened
to one row per decision with raw behaviour only.

Representation (deliberately not conventional hand categories):
  token    the action as a behavioural symbol: F fold, X check, C call, S small aggression (raise-to < 0.6 of
           the pot it faces), L large aggression (>= 0.6), A aggression that puts the actor all-in
  context  only what any observer sees: street (pre/post), facing a bet or not, own stack depth (<15, 15-40,
           40+ bb), heads-up in the hand or multiway
  truth    the seat's spec (its decision rule) and, for scoring only, its hole cards' strength class. Methods
           never see either; they are used to score what a method discovered.

Rows also carry chronology (tournament, hand, order) so phase and change experiments can use the sequence.

Split rule (charter): a tournament block t goes to 'fit' or 'check' by a fixed hash, so every rotation of the same
deals lands on the same side. Confirmation never uses these records: it needs fresh seeds (9960-9969).
"""
from __future__ import annotations

import gzip
import hashlib
import json
import multiprocessing as mp
import os

import numpy as np

from poker.reads.regime import made_class
from poker.strategy.equity import preflop_rank
from selfplay.detect import walk

TOKENS = "FXCSLA"
BOARD_N = {0: 0, 1: 3, 2: 4, 3: 5}
FIELDS = ("pop", "t", "rot", "e", "spec", "h", "k", "street", "facing", "depth", "hu", "token", "stack_bb",
          "pot_frac", "stage", "pos", "prev_net_bb", "strength", "price", "raises", "n_in", "size_frac")
STAGES = ("early", "middle", "bubble", "itm", "heads_up")
POSITIONS = ("UTG", "HJ", "CO", "BTN", "SB", "BB")
N_CONTEXT = 2 * 2 * 3 * 2


def split_of(t: int) -> str:
    """'fit' (60%) or 'check' (40%) by a fixed hash of the tournament block."""
    return "fit" if int(hashlib.sha256(f"alien-split/1:{t}".encode()).hexdigest(), 16) % 5 < 3 else "check"


def depth_of(stack_bb: float) -> int:
    return 0 if stack_bb < 15 else 1 if stack_bb < 40 else 2


def context_id(street: int, facing: int, depth: int, hu: int) -> int:
    return ((min(street, 1) * 2 + facing) * 3 + depth) * 2 + hu


def strength(hole, board, street) -> int:
    """Scoring-only truth: 0..2 preflop rank tertile, or 0 weak / 1 pair / 2 two pair+ after the flop."""
    if street == 0:
        r = preflop_rank(hole)
        return 0 if r < 1 / 3 else 1 if r < 2 / 3 else 2
    mc = made_class(hole, board)
    return {"weak": 0, "medium": 1, "strong": 2}[mc]


def _rows(args):
    line, pop = args
    rec = json.loads(line)
    hands = {hd["h"]: hd for hd in rec["history"]["hands"]}
    after = {}
    for h, hd in hands.items():
        for k, before, behind in walk(hd):
            after[(h, k)] = (before, behind)
    last_net = {}
    prev_net = {}
    for h in sorted(hands):
        hd = hands[h]
        for i, e in enumerate(hd["entrants"]):
            prev_net[(h, e)] = last_net.get(e, 0.0)
            last_net[e] = hd["payoffs"][i] / hd["bb"]
    out = []
    for d in rec["decisions"]:
        hd = hands[d["h"]]
        kind, amt = d["action"]
        before, behind = after[(d["h"], d["k"])]
        size = 0.0
        if kind == "f":
            tok = "F"
        elif kind == "c":
            tok = "C" if d["to_call"] > 0 else "X"
        elif behind == 0:
            tok = "A"
        else:
            face = d["pot"] + d["to_call"]
            size = (amt - max(before[1])) / max(1, face)
            tok = "S" if size < 0.6 else "L"
        board = hd["board"][:BOARD_N[d["street"]]]
        out.append((pop, rec["t"], rec["rotation"], d["e"], rec["lineup"][d["e"]], d["h"], d["k"], d["street"],
                    int(d["to_call"] > 0), depth_of(d["stack_bb"]), int(d["n_in_hand"] == 2), TOKENS.index(tok),
                    d["stack_bb"], d["pot"] / max(1, d["stack_bb"] * hd["bb"]), STAGES.index(d["stage"]),
                    POSITIONS.index(d["pos"]) if d["pos"] in POSITIONS else 0,
                    prev_net.get((d["h"], d["e"]), 0.0), strength(hd["hole"][d["seat"]], board, d["street"]),
                    d["pot_odds"], d["raises"], d["n_in_hand"], round(size, 3)))
    return out


def load(root: str, cache: str, arm: str = "reference", workers: int = 4) -> dict:
    """All populations under root (root/<pop>/<arm>/records.jsonl.gz) -> dict of numpy columns, cached as npz."""
    if os.path.exists(cache):
        z = np.load(cache, allow_pickle=True)
        if set(FIELDS) <= set(z.files):
            return {k: z[k] for k in z.files}
    pops = sorted(p for p in os.listdir(root) if os.path.exists(os.path.join(root, p, arm, "records.jsonl.gz")))
    rows = []
    with mp.Pool(workers) as pool:
        for pop in pops:
            with gzip.open(os.path.join(root, pop, arm, "records.jsonl.gz"), "rt") as f:
                for part in pool.imap_unordered(_rows, ((ln, pop) for ln in f), chunksize=8):
                    rows.extend(part)
    cols = {name: np.array([r[i] for r in rows]) for i, name in enumerate(FIELDS)}
    np.savez_compressed(cache, **cols)
    return cols
