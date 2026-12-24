"""X2 model-assisted estimate (read-only): the value of the general belief's river checks, with Slumbot's mixed
response integrated out by the dev-fitted response models instead of taken from the one sample that happened.

For each held-out river value bet the general arm (A3) would check: Slumbot's real cards are known, so
  bet line   = sum over Slumbot's responses with the fitted P(fold / call / raise | its real hand, context):
               fold -> L1.1 wins the pot; call -> exact showdown with the real cards; raise -> the realised result
               when it happened, else (not observable) treated as a call (stated, small share);
  check line = button: showdown with the real cards (exact); big blind: Slumbot bets with fitted P(bet | real hand)
               at half pot, L1.1 continues by the belief rule (as in belief_ablation.py), else check-down.
The difference has far less variance than the realised estimate but is only as good as the fitted Slumbot
response models (A5 reliability on held-out: bins within 0.04).

    python -m research.external.x2_model_assisted --part holdout
"""
from __future__ import annotations

import argparse
import json
import math

import numpy as np

from . import belief_x1x2 as X
from .belief_ablation import belief, design, features, p_continue
from .river_diag import load


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", default="holdout")
    ap.add_argument("--params", default="results/external/slumbot/belief_ablation_params.json")
    a = ap.parse_args()
    P = json.load(open(a.params))
    hands, decs = load(a.part)
    H = {r["key"]: r for r in hands}
    n = len(hands)
    rows = []
    for d in decs:
        if d["street"] != 3 or d["to_call"] != 0 or d["action"][0] != "b" or d["explain"].get("why") != "value bet":
            continue
        r = H[d["key"]]
        board = r["board"][:5]
        b = belief("A3_generic", d, r["board"], P)
        Bt, Pt = int(d["action"][1:]) - d["my_bet"], d["pot"]
        s = X.scores(board)
        mine = s[X.hidx(d["hole"])]
        win = np.where(s > mine, 1.0, np.where(s == mine, 0.5, 0.0))
        wc = b * p_continue("A3_generic", b, board, 3, Bt / Pt, P)
        ev_bet = (1 - wc.sum()) * Pt + float((wc * (win * (Pt + 2 * Bt) - Bt)).sum())
        ev_check_cd = float((b * win).sum()) * Pt
        if ev_bet > ev_check_cd:   # the frozen general rule (check-down EV), as in the X3 candidate
            continue
        ai = X.hidx(r["bot_hole"])
        w = float(win[ai])
        D = design(features(board), 3, Bt / Pt, False)[ai:ai + 1]
        pc = float(X.sig(D @ np.array(P["w_cont"]))[0])
        pr = pc * float(X.sig(D @ np.array(P["w_raise"]))[0])
        bet_line = (1 - pc) * Pt + (pc - pr) * (w * (Pt + 2 * Bt) - Bt) + pr * (w * (Pt + 2 * Bt) - Bt)
        if d["me"] == 1:
            check_line = w * Pt
        else:
            S = P["river_bet_after_check_median_frac"] * Pt
            pbet = X.sig(design(features(board), 3, 1.0, False) @ np.array(P["w_river_bet_after_check"]))
            wb = b * pbet
            call = float((wb * win).sum() / max(wb.sum(), 1e-12)) >= S / (Pt + 2 * S)
            pb = float(pbet[ai])
            check_line = (1 - pb) * w * Pt + pb * ((w * (Pt + 2 * S) - S) if call else 0.0)
        rows.append({"pos": "BB" if d["me"] == 0 else "BTN", "gain": (check_line - bet_line) / X.BB})
    out = {"part": a.part, "hands": n}
    for pos in ("BB", "BTN", "all"):
        g = [x["gain"] for x in rows if pos == "all" or x["pos"] == pos]
        v = np.zeros(n)
        v[:len(g)] = g
        out[pos] = {"checks": len(g), "gain_bb_per_100": round(float(v.sum() / n * 100), 2),
                    "ci95": round(float(1.96 * v.std(ddof=1) * 100 / math.sqrt(n)), 2)}
    print(json.dumps(out, indent=1))
    json.dump(out, open(f"results/external/slumbot/x2_model_assisted_{a.part}.json", "w"), indent=1)


if __name__ == "__main__":
    main()
