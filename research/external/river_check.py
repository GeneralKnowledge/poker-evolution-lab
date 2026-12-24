"""Apply the frozen pass rules H1-H6 (experiments/slumbot_river_hypotheses.md, f546785) to one part of the data.

    .venv/bin/python -m research.external.river_check --part holdout --out results/external/slumbot/river_holdout_check.json
"""
from __future__ import annotations

import argparse
import json
import random

from .river_diag import (BIG, PARTS, ci, exact_eq, load, pit, qualifying, slumbot_calls_before, slumbot_reply,
                         section_a, section_c, section_e, section_f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=PARTS, required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    hands, decs = load(a.part)
    n = len(hands)
    H = {r["key"]: r for r in hands}
    rng = random.Random(7)
    res = {"part": a.part, "hands": n, "allin_adj_bb_per_100": ci([h["allin_adj"] for h in hands])}
    # H1
    A = section_a(hands, decs, n)
    lost = A["chips_in_lost"]
    own = sum(v["share"] for k, v in lost.items() if "own bet/raise" in k)
    calls = sum(v["share"] for k, v in lost.items() if ": call" in k)
    res["H1"] = {"own_share": round(own, 3), "call_share": round(calls, 3), "pass": own >= 0.70 and calls <= 0.20,
                 "money_map": A}
    # H2 pooled river value bets
    st, ac = [], []
    for d in decs:
        if d["street"] == 3 and d["action"][0] == "b" and d["explain"].get("why") in ("value bet", "value raise"):
            if slumbot_reply(d, H[d["key"]]["action"]) != "f":
                st.append(d["explain"]["eq"])
                ac.append(exact_eq(d["hole"], H[d["key"]]["bot_hole"], d["board"]))
    m, h = ci(ac)
    res["H2"] = {"n": len(ac), "stated": ci(st), "actual": [m, h], "gap": round(sum(st) / len(st) - m, 3),
                 "pass": m + h < 0.5 and sum(st) / len(st) - m >= 0.20}
    # H3
    g = {0: [], 2: []}
    for d in decs:
        if d["street"] != 3 or not H[d["key"]]["bot_hole"]:
            continue
        c = min(slumbot_calls_before(d), 2)
        if c in g:
            p = pit(d, H[d["key"]]["bot_hole"], rng)
            if p is not None:
                g[c].append(p)
    p0, p2 = sum(g[0]) / len(g[0]), sum(g[2]) / len(g[2])
    res["H3"] = {"pit_no_call": round(p0, 3), "pit_2plus_calls": round(p2, 3), "n": [len(g[0]), len(g[2])],
                 "pass": p2 >= 0.60 and p2 - p0 >= 0.15}
    # H4
    E = section_e(hands, decs, rng)
    res["H4"] = {**E, "pass": abs(E["stated_minus_4000_sample"][0]) < 0.01 and E["mean_abs"] < 0.05}
    # H5
    C = section_c(hands, decs, n)
    v = C.get("all", {}).get("call_value_bb_per_100", 0.0)
    res["H5"] = {"river_call_value_bb_per_100": v, "n": C.get("all", {}).get("n", 0), "pass": v > -5}
    # H6
    F = section_f(hands, decs, n)
    res["H6"] = {"bb_fold_to_open": F["BB facing an open"]["fold"],
                 "bb_large_pot": F["BB"]["large_pot_bb_per_100_of_all_hands"],
                 "btn_large_pot": F["BTN"]["large_pot_bb_per_100_of_all_hands"],
                 "pass": F["BB facing an open"]["fold"] < 0.05 and F["BB"]["large_pot_bb_per_100_of_all_hands"] <
                 F["BTN"]["large_pot_bb_per_100_of_all_hands"], "position": F}
    json.dump(res, open(a.out, "w"), indent=1)
    for k in ("H1", "H2", "H3", "H4", "H5", "H6"):
        print(k, {x: y for x, y in res[k].items() if x not in ("money_map", "position")})


if __name__ == "__main__":
    main()
