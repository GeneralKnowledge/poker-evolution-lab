"""Investigation 1: where does the all-in equity gap come from?

For every decision of the agent under study that faces a bet and records an equity estimate:

  a  stated equity      what the agent computed (its own Monte Carlo, 150 draws for the reference; 1000 in the
                        shove-response path)
  b  modelled equity    the SAME modelled ranges the agent used (its recorded widths / narrowing), recomputed
                        with `precise` draws: a - b is Monte Carlo error, nothing else
  c  true equity        against the opponents' ACTUAL holdings at that moment (exact enumeration of the missing
                        board cards when two or fewer are missing, else 4,000 runouts, standard error < 0.008). Never the hand's result,
                        so runout luck is not in it.

Why c is a fair yardstick even though calls are selected: the actual holdings are a draw from the opponents'
true ranges given everything public, and b is a function of the agent's information state. So E[c | b, info]
equals the equity against the true range, whatever the agent then does. Binning c by b (not by a, which carries
its own noise) gives calibration of the range model without the winner's curse of selecting on a.

Decomposition reported per group (street, number of opponents, opponent type, price, facing all-in, action):
  Monte Carlo error   mean(a - b), mean |a - b|
  model error         mean(b - c)                  (range model too wide / too narrow)
  threshold use       P(continue | b >= price + 0.05), P(continue | b <= price - 0.05)   (the rule, not the estimate)
  chip EV             heads-up all-in calls only (exact): believed b*(pot+call)-call vs true c*(pot+call)-call;
                      folds facing a heads-up all-in: what calling would have been worth on c

Intervals: 95% bootstrap over tournaments (clusters = (t, rotation)).
"""
from __future__ import annotations

import multiprocessing as mp
import random
from collections import defaultdict

from poker.strategy.ranges import equity_vs_ranges
from sng.engine import derive

from ..detect import walk
from .common import BOARD_N, boot_ci, mean, opp_bucket, price_bucket, r4, true_equity


def _rows_of(rec: dict, specs: set, post_cap: float, precise: int, pre_cap: float = 0.4) -> list[dict]:
    hands = {hd["h"]: hd for hd in rec["history"]["hands"]}
    rng = random.Random(derive("p7-inv-equity/1", rec["seed"], rec["t"], rec["rotation"]))
    lineup = rec["lineup"]
    flows = {h: list(walk(hd)) for h, hd in hands.items()}
    rows = []
    for d in rec["decisions"]:
        w = d.get("why") or {}
        if lineup[d["e"]] not in specs or d["to_call"] <= 0 or not isinstance(w, dict) or "eq" not in w:
            continue
        hd = hands[d["h"]]
        m = len(hd["seats"])
        folded = {a[1] for a in hd["actions"][:d["k"]] if a[2] == "f"}
        opps = [i for i in range(m) if i != d["seat"] and i not in folded]
        if not opps:
            continue
        board = hd["board"][:BOARD_N[d["street"]]]
        hole = hd["hole"][d["seat"]]
        if "widths" in w:
            widths, keeps = list(w["widths"]), (list(w["keeps"]) if "keeps" in w else None)
            mode = "e1"
        elif "width" in w:
            widths, keeps, mode = [w["width"]], None, "shove_response"
        else:
            continue
        if len(widths) != len(opps):
            continue  # recorded ranges do not line up with the live opponents: skip rather than guess
        if not d["facing_allin"] and rng.random() > (post_cap if d["street"] > 0 else pre_cap):
            continue  # subsample ordinary spots (all-in spots are always kept); precise equity is slow
        _k, (_inv, sbets, _beh), _after = flows[d["h"]][d["k"]]
        excess = max(0, max(sbets) - (sbets[d["seat"]] + d["to_call"]))  # part of a bet we cannot win
        b = equity_vs_ranges(hole, board, widths, precise, rng, keeps)
        holes = [hole] + [hd["hole"][i] for i in opps]
        c = true_equity(holes, board, 0, 4000, rng)
        req = w.get("eq_needed_icm", w.get("req"))
        agg = d["last_aggressor"]
        opp_type = lineup[hd["entrants"][agg]] if agg is not None and agg != d["seat"] else "none"
        rows.append({
            "cluster": (rec["t"], rec["rotation"]), "street": d["street"], "n_opp": len(opps), "opp_type": opp_type,
            "price": d["pot_odds"], "req": req, "facing_allin": d["facing_allin"], "action": d["action"][0],
            "mode": mode, "a": w["eq"], "b": b, "c": c, "pot": d["pot"] - excess, "to_call": d["to_call"],
            "bb": hd["bb"], "hu_allin": d["facing_allin"] and len(opps) == 1})
    return rows


def _job(args):
    path_line, specs, post_cap, precise, pre_cap = args
    import json
    return _rows_of(json.loads(path_line), set(specs), post_cap, precise, pre_cap)


def collect(run_dir: str, specs: list[str], post_cap: float = 0.15, precise: int = 1000, workers: int = 4,
            pre_cap: float = 0.4) -> list:
    """All facing-all-in decisions; a pre_cap / post_cap share of the other facing-bet decisions."""
    import gzip
    import json
    import os
    path = os.path.join(run_dir, "records.jsonl.gz")
    with gzip.open(path, "rt") as f:
        lines = f.readlines()
    with mp.get_context("fork").Pool(workers) as pool:
        out = pool.map(_job, [(ln, specs, post_cap, precise, pre_cap) for ln in lines], chunksize=4)
    rows = [r for rs in out for r in rs]
    _ = json  # noqa
    return rows


def _group_stats(rows):
    cl = defaultdict(list)
    for r in rows:
        cl[r["cluster"]].append(r)
    out = {"n": len(rows), "a": r4(mean(r["a"] for r in rows)), "b": r4(mean(r["b"] for r in rows)),
           "c": r4(mean(r["c"] for r in rows)),
           "mc_err": r4(mean(r["a"] - r["b"] for r in rows)), "mc_abs": r4(mean(abs(r["a"] - r["b"]) for r in rows)),
           "model_err": r4(mean(r["b"] - r["c"] for r in rows))}
    out["model_err_ci"] = boot_ci(cl, lambda rs: mean(r["b"] - r["c"] for r in rs) if rs else None)
    return out


def _threshold(rows):
    out = {}
    for name, sel in (("model_says_continue", lambda r: r["req"] is not None and r["b"] >= r["req"] + 0.05),
                      ("model_says_fold", lambda r: r["req"] is not None and r["b"] <= r["req"] - 0.05),
                      ("near_threshold", lambda r: r["req"] is not None and abs(r["b"] - r["req"]) < 0.05)):
        rs = [r for r in rows if sel(r)]
        out[name] = {"n": len(rs), "continue_rate": r4(mean(r["action"] != "f" for r in rs))}
    return out


def _ev(rows):
    """Heads-up all-in decisions: chip EV of calling (bb), believed (b) vs true (c)."""
    def ev(r, e):
        return (e * (r["pot"] + r["to_call"]) - r["to_call"]) / r["bb"]
    out = {}
    for act, label in (("c", "calls"), ("f", "folds")):
        rs = [r for r in rows if r["hu_allin"] and r["action"] == act]
        cl = defaultdict(list)
        for r in rs:
            cl[r["cluster"]].append(r)
        out[label] = {"n": len(rs),
                      "believed_ev_bb": r4(mean(ev(r, r["b"]) for r in rs)),
                      "true_ev_bb": r4(mean(ev(r, r["c"]) for r in rs)),
                      "true_ev_ci": boot_ci(cl, lambda x: mean(ev(r, r["c"]) for r in x) if x else None),
                      "negative_true_ev_share": r4(mean(ev(r, r["c"]) < 0 for r in rs)),
                      "total_true_ev_bb": r4(sum(ev(r, r["c"]) for r in rs))}
    return out


def analyse(rows: list) -> dict:
    groups = {
        "street": lambda r: ["pre-flop", "flop", "turn", "river"][r["street"]],
        "opponents": lambda r: opp_bucket(r["n_opp"]),
        "opponent_type": lambda r: r["opp_type"],
        "price": lambda r: price_bucket(r["price"]),
        "facing_allin": lambda r: "all-in" if r["facing_allin"] else "not all-in",
        "action": lambda r: {"f": "fold", "c": "call", "r": "raise"}[r["action"]],
        "mode": lambda r: r["mode"],
    }
    out = {"all": _group_stats(rows), "by": {}}
    for g, key in groups.items():
        parts = defaultdict(list)
        for r in rows:
            parts[key(r)].append(r)
        out["by"][g] = {k: _group_stats(v) for k, v in sorted(parts.items()) if len(v) >= 20}
    calib = defaultdict(list)
    for r in rows:
        calib[min(9, int(r["b"] * 10))].append(r)
    out["calibration_by_modelled"] = {f"{k / 10:.1f}": {"n": len(v), "b": r4(mean(r["b"] for r in v)),
                                                        "c": r4(mean(r["c"] for r in v))}
                                      for k, v in sorted(calib.items())}
    sel = [r for r in rows if r["facing_allin"]]
    cal2 = defaultdict(list)
    for r in sel:
        cal2[min(9, int(r["b"] * 10))].append(r)
    out["calibration_allin"] = {f"{k / 10:.1f}": {"n": len(v), "a": r4(mean(r["a"] for r in v)),
                                                  "b": r4(mean(r["b"] for r in v)), "c": r4(mean(r["c"] for r in v))}
                                for k, v in sorted(cal2.items())}
    out["threshold"] = _threshold(rows)
    out["threshold_allin"] = _threshold(sel)
    out["hu_allin_ev"] = _ev(rows)
    return out
