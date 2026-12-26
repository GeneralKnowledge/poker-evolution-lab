"""O2 evaluation on top of `selfplay compare` output (COMPARE_DIR/<population>/{candidate,reference}/).

Paired by tournament: both arms play the same seeds, seats, rotations and opponents' seeds; only slot 0 differs.
Per population, per (t, rotation): candidate minus reference for slot 0, 95% bootstrap over blocks t.

  payout return, chip result (bb per tournament), chips by stage (bb per tournament spent in that stage)
  all-in calls (slot 0 facing an all-in): spots and calls per tournament, the TRUE chip EV of its calls
      (equity against the actual holdings, uncalled excess removed), avoidable bad calls (true equity below the
      chip price) per tournament and the bb they cost, missed good calls among folds
  call value facing any bet: summed true chip EV of slot 0's calls per tournament, overall and in the strata
      named for the no-harm check (aggressor style:tight; price >= 0.40), plus street / price / opponents /
      aggressor type breakdowns (descriptive, unpaired)
  compute: seconds per arm

Chip EV, not ICM: a call that is -EV in chips can be right under ICM; the payout numbers carry the ICM truth.
"""
from __future__ import annotations

import gzip
import json
import multiprocessing as mp
import os
import random
from collections import defaultdict

from sng.engine import derive

from ..detect import walk
from .common import BOARD_N, boot_ci, mean, opp_bucket, price_bucket, r4, true_equity

STREET = {0: "pre-flop", 1: "flop", 2: "turn", 3: "river"}


def _per_tournament(line: str) -> dict:
    rec = json.loads(line)
    hist = rec["history"]
    hands = {hd["h"]: hd for hd in hist["hands"]}
    rng = random.Random(derive("p7-o2-eval/1", rec["seed"], rec["t"], rec["rotation"]))
    lineup = rec["lineup"]
    out = {"key": (rec["t"], rec["rotation"]), "stage_bb": defaultdict(float), "calls": [], "allin_spots": 0,
           "allin_folds_missed": 0, "allin_folds_missed_bb": 0.0}
    for hd in hist["hands"]:
        if 0 in hd["entrants"]:
            seat = hd["entrants"].index(0)
            out["stage_bb"][hd["stage"]] += hd["payoffs"][seat] / hd["bb"]
    flows = {}
    for d in rec["decisions"]:
        if d["e"] != 0 or d["to_call"] <= 0:
            continue
        kind = d["action"][0]
        if kind == "r" and not d["facing_allin"]:
            continue
        if kind not in ("c", "f"):
            continue
        hd = hands[d["h"]]
        if kind == "f" and not d["facing_allin"]:
            continue
        if d["h"] not in flows:
            flows[d["h"]] = list(walk(hd))
        _k, (_inv, sbets, _beh), _after = flows[d["h"]][d["k"]]
        excess = max(0, max(sbets) - (sbets[d["seat"]] + d["to_call"]))
        pot = d["pot"] - excess
        m = len(hd["seats"])
        folded = {a[1] for a in hd["actions"][:d["k"]] if a[2] == "f"}
        opps = [i for i in range(m) if i != d["seat"] and i not in folded]
        if not opps:
            continue
        board = hd["board"][:BOARD_N[d["street"]]]
        hole = hd["hole"][d["seat"]]
        c = true_equity([hole] + [hd["hole"][i] for i in opps], board, 0, 2000, rng)
        call = min(d["to_call"], d["stack_bb"] * hd["bb"]) if d.get("stack_bb") is not None else d["to_call"]
        price = call / (pot + call)
        ev = (c * (pot + call) - call) / hd["bb"]
        agg = d["last_aggressor"]
        agg_type = lineup[hd["entrants"][agg]] if agg is not None and agg != d["seat"] else "none"
        if d["facing_allin"]:
            out["allin_spots"] += 1
        if kind == "f":
            if c > price:
                out["allin_folds_missed"] += 1
                out["allin_folds_missed_bb"] += ev
            continue
        out["calls"].append({"allin": d["facing_allin"], "street": d["street"], "price": price, "n_opp": len(opps),
                             "agg": agg_type, "c": c, "ev": ev, "bad": c < price})
    out["stage_bb"] = dict(out["stage_bb"])
    return out


def _arm(path: str, workers: int) -> dict:
    with gzip.open(os.path.join(path, "records.jsonl.gz"), "rt") as f:
        lines = f.readlines()
    with mp.get_context("fork").Pool(workers) as pool:
        per = pool.map(_per_tournament, lines, chunksize=4)
    meta = json.load(open(os.path.join(path, "run.json")))
    summ = {(b["t"], b["rotation"]): b for blk in meta["block_summaries"] for b in blk}
    buy = meta["config"]["buy_in"]
    for p in per:
        b = summ[p["key"]]
        p["payout"] = b["payout"][0] / buy
        p["bb_won"] = b["bb_won"][0]
    return {"per": {p["key"]: p for p in per}, "seconds": meta.get("seconds"), "cpu_seconds": meta.get("cpu_seconds")}


def _metrics(p: dict) -> dict:
    calls = p["calls"]
    allin = [x for x in calls if x["allin"]]
    return {
        "payout": p["payout"], "bb_won": p["bb_won"],
        "allin_spots": p["allin_spots"], "allin_calls": len(allin),
        "allin_call_ev_bb": sum(x["ev"] for x in allin),
        "allin_bad_calls": sum(x["bad"] for x in allin), "allin_bad_call_bb": sum(x["ev"] for x in allin if x["bad"]),
        "allin_missed_good_folds": p["allin_folds_missed"],
        "call_value_bb": sum(x["ev"] for x in calls),
        "call_value_tight_agg_bb": sum(x["ev"] for x in calls if x["agg"] == "style:tight"),
        "call_value_price40_bb": sum(x["ev"] for x in calls if x["price"] >= 0.40),
        **{f"stage_{k}_bb": v for k, v in p["stage_bb"].items()},
    }


PAIRED = ("payout", "bb_won", "allin_spots", "allin_calls", "allin_call_ev_bb", "allin_bad_calls",
          "allin_bad_call_bb", "allin_missed_good_folds", "call_value_bb", "call_value_tight_agg_bb",
          "call_value_price40_bb")


def paired(cand: dict, ref: dict) -> dict:
    keys = sorted(set(cand["per"]) & set(ref["per"]))
    rows = []
    stages = set()
    for k in keys:
        mc, mr = _metrics(cand["per"][k]), _metrics(ref["per"][k])
        stages |= {x for x in list(mc) + list(mr) if x.startswith("stage_")}
        rows.append((k, mc, mr))
    out = {"tournaments": len(rows)}
    clusters = defaultdict(list)
    for k, mc, mr in rows:
        clusters[k[0]].append((mc, mr))
    for name in list(PAIRED) + sorted(stages):
        def stat(xs, name=name):
            return mean(a.get(name, 0.0) - b.get(name, 0.0) for a, b in xs)
        allrows = [x for v in clusters.values() for x in v]
        out[name] = {"candidate": r4(mean(a.get(name, 0.0) for a, _ in allrows)),
                     "reference": r4(mean(b.get(name, 0.0) for _, b in allrows)),
                     "diff": r4(stat(allrows)), "ci": boot_ci(clusters, stat)}
    return out


def _strata(arm: dict) -> dict:
    calls = [x for p in arm["per"].values() for x in p["calls"]]
    keys = {"street": lambda x: STREET[x["street"]], "price": lambda x: price_bucket(x["price"]),
            "opponents": lambda x: opp_bucket(x["n_opp"]), "aggressor_type": lambda x: x["agg"],
            "allin": lambda x: "all-in" if x["allin"] else "bet"}
    out = {}
    for kn, kf in keys.items():
        g = defaultdict(list)
        for x in calls:
            g[kf(x)].append(x)
        out[kn] = {k: {"calls": len(v), "mean_true_ev_bb": r4(mean(y["ev"] for y in v)),
                       "bad_share": r4(mean(y["bad"] for y in v)), "mean_true_eq": r4(mean(y["c"] for y in v))}
                   for k, v in sorted(g.items())}
    return out


def evaluate(compare_dir: str, workers: int = 4) -> dict:
    comp = json.load(open(os.path.join(compare_dir, "compare.json")))
    res = {"candidate": comp["candidate"], "reference": comp["reference"], "seed": comp["seed"],
           "blocks": comp["blocks"], "populations": {}}
    pooled_clusters = defaultdict(list)
    for pop in comp["populations"]:
        cand = _arm(os.path.join(compare_dir, pop, "candidate"), workers)
        ref = _arm(os.path.join(compare_dir, pop, "reference"), workers)
        pr = paired(cand, ref)
        res["populations"][pop] = {
            "paired": pr, "compare": comp["populations"][pop],
            "strata_candidate": _strata(cand), "strata_reference": _strata(ref),
            "seconds": {"candidate": cand["seconds"], "reference": ref["seconds"]},
            "cpu_seconds": {"candidate": cand["cpu_seconds"], "reference": ref["cpu_seconds"]}}
        for k in sorted(set(cand["per"]) & set(ref["per"])):
            pooled_clusters[(pop, k[0])].append((_metrics(cand["per"][k]), _metrics(ref["per"][k])))
    pooled = {}
    allrows = [x for v in pooled_clusters.values() for x in v]
    for name in PAIRED:
        def stat(xs, name=name):
            return mean(a[name] - b[name] for a, b in xs)
        pooled[name] = {"diff": r4(stat(allrows)), "ci": boot_ci(pooled_clusters, stat)}
    res["pooled"] = pooled
    res["tournaments"] = len(allrows)
    return res


def decide(ev: dict) -> dict:
    """Pre-registered O2 rules (experiments/o2_observer_equity_prereg.md)."""
    pp = ev["pooled"]["payout"]
    lo, hi = pp["ci"]
    p1 = "improves" if lo > 0 else ("non-inferior" if lo > -0.03 else "not shown non-inferior")
    worse_pops = [p for p, v in ev["populations"].items() if v["paired"]["payout"]["ci"][1] < 0]
    harms = [k for k in ("call_value_tight_agg_bb", "call_value_price40_bb") if ev["pooled"][k]["ci"][1] < 0]
    gates = {"P1": p1, "P2_no_population_worse": not worse_pops, "P4_no_harm_tight_or_expensive": not harms}
    if p1 == "improves" and gates["P2_no_population_worse"] and gates["P4_no_harm_tight_or_expensive"]:
        verdict = "improvement candidate (a frozen Level-1 gate and the user's decision would still be needed)"
    elif p1 != "not shown non-inferior" and gates["P2_no_population_worse"] and gates["P4_no_harm_tight_or_expensive"]:
        verdict = "non-inferior, no demonstrated gain"
    else:
        verdict = "not accepted"
    al = ev["pooled"]
    return {"gates": gates, "worse_populations": worse_pops, "harmed": harms, "verdict": verdict,
            "P3_allin_reported": {k: al[k] for k in ("allin_calls", "allin_call_ev_bb", "allin_bad_calls",
                                                       "allin_bad_call_bb", "allin_missed_good_folds")}}
