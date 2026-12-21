"""Blind sample for a third evaluator: disagreements shown as option A / option B in random order,
public information + the actor's own cards only. Which bot chose which option, the EVs and the
category go to a separate key file.

Sample: spots whose replay verdict is clear (|D| > 2 runout-SE), half where the reference was better
and half where E1-A was better, stratified across references, so the evaluator's agreement with the
measured winner can be scored.
"""
from __future__ import annotations

import argparse
import gzip
import json
import random

SEAT_NAMES = {6: ["SB", "BB", "UTG", "HJ", "CO", "BTN"]}
STREETS = ["preflop", "flop", "turn", "river"]


def describe_action(a: str, to_call: int) -> str:
    if a == "fold":
        return "fold"
    if a == "call":
        return "check" if to_call == 0 else f"call {to_call / 100:g} bb"
    return f"bet/raise to {int(a.split(':')[1]) / 100:g} bb"


def spot_text(r) -> str:
    names = SEAT_NAMES.get(len(r["stacks"]), [f"seat{i}" for i in range(len(r["stacks"]))])
    lines = [f"Six-max no-limit hold'em, blinds 0.5/1 bb, everyone started the hand with 100 bb.",
             f"You are {names[r['seat']]} holding {' '.join(r['hole'])}.",
             f"Board: {' '.join(r['board']) or '(none yet)'} ({STREETS[r['street']]})."]
    hist = []
    for st, seat, kind, amt in r["history"]:
        who = names[seat] if seat != r["seat"] else "You"
        txt = "folds" if kind == "f" else ("bets/raises to %g bb" % (amt / 100) if kind == "r" else
                                         ("checks" if amt == 0 else "calls %g bb" % (amt / 100)))
        if who == "You":
            txt = txt.replace("folds", "fold").replace("checks", "check").replace("calls", "call").replace(
                "bets/raises", "bet/raise")
        hist.append(f"[{STREETS[st]}] {who} {txt}")
    lines.append("Action so far: " + ("; ".join(hist) if hist else "none"))
    live = [names[i] for i, a in enumerate(r["active"]) if a and i != r["seat"]]
    lines.append(f"Pot {r['pot'] / 100:g} bb, to call {r['to_call'] / 100:g} bb, your stack {r['stack'] / 100:g} bb. "
                 f"Opponents still in: {', '.join(live)} (stacks " +
                 ", ".join(f"{r['stacks'][i] / 100:g}" for i, a in enumerate(r['active']) if a and i != r['seat']) + " bb).")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inp")
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--seed", type=int, default=20261220)
    ap.add_argument("--out", required=True)
    ap.add_argument("--key", required=True)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    pool = {"ref_better": [], "e1a_better": []}
    for line in gzip.open(a.inp, "rt"):
        r = json.loads(line)
        if "job" in r:
            continue
        for ref, p in r["per_ref"].items():
            m, se = p["d_e1a_cont"]
            if se > 0 and abs(m) > 2 * se:
                pool["ref_better" if m > 0 else "e1a_better"].append((r, ref, p))
    picked = []
    for side in pool:
        rng.shuffle(pool[side])
        by_ref = {"sharingan": [], "fullhouse": []}
        for item in pool[side]:
            by_ref[item[1]].append(item)
        for ref in by_ref:
            picked += by_ref[ref][: a.n // 4]
    rng.shuffle(picked)
    spots, key = [], []
    for i, (r, ref, p) in enumerate(picked):
        opts = [("e1a", r["e1a"]), (ref, p["action"])]
        rng.shuffle(opts)
        spots.append({"id": i, "situation": spot_text(r),
                      "A": describe_action(opts[0][1], r["to_call"]), "B": describe_action(opts[1][1], r["to_call"])})
        key.append({"id": i, "A": opts[0][0], "B": opts[1][0], "ref": ref, "cat": p["cat"], "table": r["table"],
                    "d_bb": p["d_e1a_cont"][0], "se": p["d_e1a_cont"][1],
                    "better": "A" if (opts[0][0] == "e1a") == (p["d_e1a_cont"][0] < 0) else "B"})
    json.dump(spots, open(a.out, "w"), indent=1)
    json.dump(key, open(a.key, "w"), indent=1)
    print(len(spots), "spots")


if __name__ == "__main__":
    main()
