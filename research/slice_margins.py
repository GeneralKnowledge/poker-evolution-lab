"""Level 1 slice statistics for margin-setting (dev data only).

For each field and each candidate-minus-reference pair, this computes the paired difference in the
candidate's all-in-adjusted chip EV (big blinds per tournament) inside each Level 1 slice, with the
paired tournament block as the unit (never the single hand), and the 95% half-width that the same
comparison would have at the confirmation block count.

Slices (Level 1 spec, 21 December):
  band      effective-stack band, primary convention. Preflop and postflop alike, per hand: the largest
            effective stack (min of ours and theirs) against the opponents still live at our first
            preflop action. Bands are closed below, open above: [0,5) [5,10) [10,15) [15,25) [25,40)
            [40,60) [60,inf).
  band_min  same, smallest covering effective stack (diagnostic).
  pos       position (heads-up: BTN / BB).
  cause     what moved the candidate into its current own-stack band: "pots" (chips won or lost) or
            "clock" (a blind/ante increase alone), "start" before any band change (diagnostic).

Usage:
  python research/slice_margins.py --hist /home/user/dis/e1c --seed 43 --ref E1-B+HU --cand E1-C \
      --confirm-blocks 300 --out results/slice_margins_43.json
"""
from __future__ import annotations

import argparse
import ast
import gzip
import json
import functools
import math
import os
from collections import defaultdict

from poker.agents.e1b_hu import seat_name_fixed
from poker.evaluation.metrics import mean_ci

EDGES = [0, 5, 10, 15, 25, 40, 60]
LABELS = ["0-5", "5-10", "10-15", "15-25", "25-40", "40-60", "60+"]
FIELDS = ["soft", "competent", "deceptive", "weak_station", "weak_passive", "weak_lag", "weak_fitfold",
          "weak_beginner", "weak_mixed"]


def band(bb: float) -> str:
    """Non-overlapping band: [lo, hi). Exactly 5 bb is in 5-10."""
    k = 0
    for i, e in enumerate(EDGES):
        if bb >= e:
            k = i
    return LABELS[k]


def _actions(hd):
    a = hd["actions"]
    return ast.literal_eval(a) if isinstance(a, str) else a


def live_at_first_action(hd, me: int) -> list[int]:
    """Opponents (player indices) not folded when `me` first acts preflop (all others if we never act)."""
    n = len(hd["entrants"])
    folded = set()
    for street, p, act, _amt in _actions(hd):
        if street != 0:
            break
        if p == me:
            break
        if act == "f":
            folded.add(p)
    return [p for p in range(n) if p != me and p not in folded]


def slices_of_tournament(h: dict) -> dict:
    """slot-0 entrant: {(kind, key): bb won} for one tournament history."""
    out = defaultdict(float)
    own_band, cause, prev_bb = None, "start", None
    for hd in h["hands"]:
        if 0 not in hd["entrants"]:
            break
        i = hd["entrants"].index(0)
        n = len(hd["entrants"])
        bb = hd["bb"]
        st = hd["stacks"]
        x = hd["allin_adj"][i] / bb
        nb = band(st[i] / bb)
        if own_band is not None and nb != own_band:
            # band moved: clock if the same chips at the previous big blind would still be in the old band
            cause = "clock" if prev_bb and prev_bb != bb and band(st[i] / prev_bb) == own_band else "pots"
        own_band, prev_bb = nb, bb
        opp = live_at_first_action(hd, i) or [p for p in range(n) if p != i]
        eff = [min(st[i], st[p]) / bb for p in opp]
        for key in (("band", band(max(eff))), ("band_min", band(min(eff))),
                    ("pos", seat_name_fixed(i, n)), ("cause", f"{cause}:{nb}"), ("left", str(n)), ("all", "all")):
            out[key] += x
            out[("n",) + key] += 1
    return out


def per_block(path: str) -> dict[int, dict]:
    """t -> {(kind,key): mean bb per tournament over rotations}."""
    acc: dict[int, list] = defaultdict(list)
    with gzip.open(path, "rt") as f:
        for line in f:
            h = json.loads(line)
            acc[h["t"]].append(slices_of_tournament(h))
    out = {}
    for t, rows in acc.items():
        m = defaultdict(float)
        for r in rows:
            for k, v in r.items():
                m[k] += v / len(rows)
        out[t] = m
    return out


@functools.lru_cache(maxsize=None)
def payout_blocks(path: str) -> dict[int, float]:
    acc: dict[int, list] = defaultdict(list)
    with gzip.open(path, "rt") as f:
        for line in f:
            h = json.loads(line)
            buy_in = h["config"].get("buy_in", 1.0) if isinstance(h.get("config"), dict) else 1.0
            pay = h["payout"]
            v = pay.get("0", pay.get(0, 0.0)) if isinstance(pay, dict) else pay[0]
            acc[h["t"]].append(v / buy_in)
    return {t: sum(v) / len(v) for t, v in acc.items()}


def compare(hist: str, seed: int, field: str, ref: str, cand: str, confirm_blocks: int) -> dict:
    pr = os.path.join(hist, f"{seed}_{field}_{ref}.jsonl.gz")
    pc = os.path.join(hist, f"{seed}_{field}_{cand}.jsonl.gz")
    br, bc = per_block(pr), per_block(pc)
    ts = sorted(set(br) & set(bc))
    n = len(ts)
    scale = math.sqrt(n / confirm_blocks)
    keys = set()
    for t in ts:
        keys |= set(br[t]) | set(bc[t])
    out = {"blocks": n, "slices": {}}
    for k in sorted(k for k in keys if k[0] != "n"):
        hands = sum(br[t].get(("n",) + k, 0.0) for t in ts) / n
        d = [bc[t].get(k, 0.0) - br[t].get(k, 0.0) for t in ts]
        m, lo, hi = mean_ci(d)
        half = (hi - lo) / 2
        out["slices"][f"{k[0]}:{k[1]}"] = {"diff_bb_per_sng": m, "ci95": [lo, hi], "half_dev": half,
                                           "half_at_confirm": half * scale,
                                           "hands_per_sng": hands,
                                           "half_at_confirm_bb100": 100 * half * scale / hands if hands else None}
    pr_p, pc_p = payout_blocks(pr), payout_blocks(pc)
    d = [pc_p[t] - pr_p[t] for t in ts]
    m, lo, hi = mean_ci(d)
    out["payout"] = {"diff": m, "ci95": [lo, hi], "half_dev": (hi - lo) / 2, "half_at_confirm": (hi - lo) / 2 * scale}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hist", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--ref", default="E1-B+HU")
    ap.add_argument("--cand", action="append", default=None)
    ap.add_argument("--fields", default=",".join(FIELDS))
    ap.add_argument("--confirm-blocks", type=int, default=300)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    cands = a.cand
    assert cands, "--cand required"
    res = {"seed": a.seed, "ref": a.ref, "confirm_blocks": a.confirm_blocks, "dev_only": True, "pairs": {}}
    for c in cands:
        res["pairs"][f"{c} - {a.ref}"] = {f: compare(a.hist, a.seed, f, a.ref, c, a.confirm_blocks)
                                          for f in a.fields.split(",")}
        print(c, "done")
    with open(a.out, "w") as f:
        json.dump(res, f, indent=1)


if __name__ == "__main__":
    main()
