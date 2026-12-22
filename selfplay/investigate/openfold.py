"""Investigation 2: short-stack open-then-fold. Frequency, what the open line actually earns, and two
counterfactuals at the moment of the open.

Spot: the agent under study opens first-in pre-flop (no voluntary action before it, not the big blind) with a
raise that does not put it all-in, starting the hand with <= 15 bb.

  frequency            opens per tournament; share facing a re-raise; share then folding; stack share lost
  open line (actual)   net chips from the decision on, in bb, all-in adjusted (runout luck removed where the
                       hand went all-in): allin_adj + chips already posted. On-policy, so it includes how the
                       agent continues after the open.
  fold                 0 by definition (the posted blinds/antes are sunk either way)
  open-shove (model)   chip EV of shoving instead: sum over players behind, in acting order, of
                       P(everyone before folds) x P(this one calls) x [equity vs its calling range x final pot -
                       chips risked], plus P(all fold) x pot. Calling ranges = the population's OBSERVED call
                       rate facing a lone pre-flop shove of similar depth (top-X% of hands, X = call rate),
                       measured from the same run; first caller only, no card removal. An approximation, stated
                       as such.

Rows are grouped by start depth (<= 10, 10-15 bb) and hand strength (pre-flop percentile buckets). Chip EV only;
ICM is not applied here (most of these spots are before the bubble; the stage split is reported).
"""
from __future__ import annotations

import gzip
import json
import multiprocessing as mp
import os
import random
from collections import defaultdict

from poker.situation import action_order
from poker.strategy.equity import preflop_rank
from poker.strategy.ranges import equity_vs_ranges
from sng.engine import derive

from ..detect import walk
from .common import boot_ci, mean, r4

RANK_BUCKETS = ((0.90, "top 10%"), (0.75, "10-25%"), (0.50, "25-50%"), (0.0, "bottom 50%"))
DEPTHS = ("<=10bb", "10-15bb")


def _rank_bucket(r):
    return next(lbl for lo, lbl in RANK_BUCKETS if r >= lo)


def _depth(bb):
    return "<=10bb" if bb <= 10 else "10-15bb"


def call_rates(lines, specs) -> dict:
    """Observed call rate facing a lone pre-flop shove, by caller spec and shove depth band (scoring side)."""
    c = defaultdict(lambda: [0, 0])
    for ln in lines:
        rec = json.loads(ln)
        hands = {hd["h"]: hd for hd in rec["history"]["hands"]}
        for d in rec["decisions"]:
            if d["street"] != 0 or not d["facing_allin"]:
                continue
            hd = hands[d["h"]]
            pre = hd["actions"][:d["k"]]
            raises = [a for a in pre if a[2] == "r"]
            vol = [a for a in pre if a[2] in ("c", "r")]
            if len(raises) != 1 or len(vol) != 1:
                continue
            sh = raises[0][1]
            key = (rec["lineup"][d["e"]], _shove_band(hd["stacks"][sh] / hd["bb"]))
            for kk in (key, (key[0], "<=15")) if hd["stacks"][sh] / hd["bb"] <= 15 else (key,):
                c[kk][0] += 1
                c[kk][1] += d["action"][0] == "c"
    return {k: (v[1] / v[0], v[0]) for k, v in c.items()}


def _shove_band(bb):
    return "<=10" if bb <= 10 else "10-15" if bb <= 15 else "15-25" if bb <= 25 else "25+"


def _rows(args):
    line, specs, rates = args
    rec = json.loads(line)
    rates = {tuple(k.split("|")): v for k, v in rates.items()}
    hands = {hd["h"]: hd for hd in rec["history"]["hands"]}
    rng = random.Random(derive("p7-inv-openfold/1", rec["seed"], rec["t"], rec["rotation"]))
    lineup = rec["lineup"]
    out = []
    for d in rec["decisions"]:
        if lineup[d["e"]] not in specs or d["street"] != 0 or d["action"][0] != "r" or d["pos"] == "BB":
            continue
        hd = hands[d["h"]]
        seat, m, bb = d["seat"], len(hd["seats"]), hd["bb"]
        start_bb = hd["stacks"][seat] / bb
        if start_bb > 15 or any(a[2] in ("c", "r") for a in hd["actions"][:d["k"]]):
            continue
        flow = list(walk(hd))
        _k, (inv, sbets, behind), after = flow[d["k"]]
        if after == 0:
            continue  # an open shove, not the spot
        hole = hd["hole"][seat]
        rank = preflop_rank(hole)
        later = [x for x in hd["actions"][d["k"] + 1:] if x[0] == 0]
        faced_reraise = any(x[2] == "r" and x[1] != seat for x in later)
        mine_later = [x for x in later if x[1] == seat]
        folded_after = any(x[2] == "f" for x in mine_later)
        open_line = (hd["allin_adj"][seat] + inv[seat]) / bb
        lost_share = -hd["payoffs"][seat] / hd["stacks"][seat] if folded_after else 0.0
        # open-shove counterfactual (chip EV, first caller only)
        order = action_order(m, 0)
        behind_seats = order[order.index(seat) + 1:]
        pot = sum(inv)
        my_behind = behind[seat]
        p_reach, ev = 1.0, 0.0
        for o in behind_seats:
            spec = lineup[hd["entrants"][o]]
            rate, n = rates.get((spec, _shove_band(start_bb)), (None, 0))
            if n < 20:
                rate, n = rates.get((spec, "<=15"), (None, 0))
            if n < 20:
                ev = None  # no reliable observed calling behaviour for this opponent: not estimable
                break
            risk = min(my_behind + sbets[seat], behind[o] + sbets[o]) - sbets[seat]
            gain = min(my_behind + sbets[seat], behind[o] + sbets[o]) - sbets[o]
            eq = equity_vs_ranges(hole, [], [max(0.02, rate)], 1500, rng)
            ev += p_reach * rate * (eq * (pot + risk + gain) - risk)
            p_reach *= 1 - rate
        if ev is not None:
            ev += p_reach * pot
        # relative to folding now: folding keeps 0 change; the shove EV above counts the whole pot won and the
        # chips risked from now on, so subtract nothing else. Open line likewise counts from the decision on.
        out.append({"cluster": (rec["t"], rec["rotation"]), "depth": _depth(start_bb), "bucket": _rank_bucket(rank),
                    "stage": d["stage"], "pos": d["pos"], "faced_reraise": faced_reraise, "folded_after": folded_after,
                    "open_line_bb": open_line, "shove_bb": None if ev is None else ev / bb,
                    "lost_share": lost_share, "start_bb": start_bb, "open_to_bb": hd["actions"][d["k"]][3] / bb})
    return out, (rec["t"], rec["rotation"])


def collect(run_dir: str, specs: list[str], workers: int = 4) -> tuple[list, int, dict]:
    with gzip.open(os.path.join(run_dir, "records.jsonl.gz"), "rt") as f:
        lines = f.readlines()
    rates = call_rates(lines, specs)
    rates_s = {"|".join(k): v for k, v in rates.items()}
    with mp.get_context("fork").Pool(workers) as pool:
        res = pool.map(_rows, [(ln, specs, rates_s) for ln in lines], chunksize=4)
    rows = [r for rs, _ in res for r in rs]
    return rows, len(lines), {"|".join(k): {"call_rate": r4(v[0]), "n": v[1]} for k, v in rates.items()}


def analyse(rows: list, n_tournaments: int, rates: dict) -> dict:
    def stats(rs):
        cl = defaultdict(list)
        for r in rs:
            cl[r["cluster"]].append(r)
        return {"n": len(rs), "faced_reraise": r4(mean(r["faced_reraise"] for r in rs)),
                "folded_after_open": r4(mean(r["folded_after"] for r in rs)),
                "open_line_bb": r4(mean(r["open_line_bb"] for r in rs)),
                "open_line_ci": boot_ci(cl, lambda x: mean(r["open_line_bb"] for r in x) if x else None),
                "shove_estimable": sum(r["shove_bb"] is not None for r in rs),
                "shove_model_bb": r4(mean(r["shove_bb"] for r in rs if r["shove_bb"] is not None)),
                "open_minus_shove_bb": r4(mean(r["open_line_bb"] - r["shove_bb"] for r in rs if r["shove_bb"] is not None)),
                "open_minus_shove_ci": boot_ci(cl, lambda x: mean(r["open_line_bb"] - r["shove_bb"] for r in x
                                                                   if r["shove_bb"] is not None)),
                "open_fold_line_bb": r4(mean(r["open_line_bb"] for r in rs if r["folded_after"])),
                "mean_open_to_bb": r4(mean(r["open_to_bb"] for r in rs))}
    out = {"tournaments": n_tournaments, "opens": len(rows), "opens_per_tournament": r4(len(rows) / max(1, n_tournaments)),
           "open_folds": sum(r["folded_after"] for r in rows),
           "stack_share_lost_in_open_folds": r4(mean(r["lost_share"] for r in rows if r["folded_after"])),
           "bb_lost_in_open_folds_per_tournament": r4(-sum(r["open_line_bb"] for r in rows if r["folded_after"])
                                                      / max(1, n_tournaments)),
           "all": stats(rows), "by_depth": {}, "by_depth_bucket": {}, "by_stage": {},
           "observed_call_rates_vs_lone_shove": rates}
    for dp in DEPTHS:
        rs = [r for r in rows if r["depth"] == dp]
        if rs:
            out["by_depth"][dp] = stats(rs)
        for _lo, b in RANK_BUCKETS:
            rb = [r for r in rs if r["bucket"] == b]
            if len(rb) >= 10:
                out["by_depth_bucket"][f"{dp} {b}"] = stats(rb)
    for st in sorted({r["stage"] for r in rows}):
        rs = [r for r in rows if r["stage"] == st]
        if len(rs) >= 10:
            out["by_stage"][st] = stats(rs)
    return out
