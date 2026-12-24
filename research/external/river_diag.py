"""Large-pot river failure diagnosis for L1.1 vs Slumbot (read-only; L1.1 unchanged).

Input: the per-decision replay (`slumbot_replay.py`, every decision checked against the live action) and the hand
log. Hands are split by index so hypotheses can be developed on one part and tested on another:
  dev       seed 423 hands 0-9999
  holdout   seed 423 hands 10000-19999, and the seed 420 pilot (1,700 hands)

Sections (all chip figures in bb per 100 hands of the subset):
  A  money map of the qualifying hands (river showdown, >= 50 bb changed hands): which street and which kind of L1.1
     action (own bet/raise = pot building, call = calling) put the chips in, losers vs winners
  B  L1.1's value bets by street and seat: Slumbot's response, L1.1's stated equity (vs its whole assumed range) and
     its exact equity against Slumbot's actual hand when Slumbot continued
  C  river calls facing a bet: stated equity, price, actual win rate, realised value of calling vs folding
  D  range check: where Slumbot's actual hand falls inside the range L1.1 assumed (PIT; 0.5 = calibrated)
  E  equity calculation check: L1.1's 150-sample Monte Carlo vs 4,000 samples on the same assumed range
  F  position: pre-flop big-blind defence and results by seat

    .venv/bin/python -m research.external.river_diag --part dev --out results/external/slumbot/river_dev.json
"""
from __future__ import annotations

import argparse
import gzip
import itertools
import json
import math
import random
from collections import defaultdict

from poker.strategy.cards import DECK
from poker.strategy.fasteval import ID, ev
from poker.strategy.ranges import board_threshold, equity_vs_ranges, sample_from_range

R = "results/external/slumbot/"
PARTS = {"dev": [("423", 0, 10000)], "holdout": [("423", 10000, 20000), ("420", 0, 1700)],
         "all": [("423", 0, 20000), ("420", 0, 1700)]}
BIG = 5000  # chips changing hands for a "large pot" (50 bb)


def load(part):
    hands, decs = [], []
    for seed, lo, hi in PARTS[part]:
        H = {}
        for line in open(f"{R}l11_seed{seed}.jsonl"):
            r = json.loads(line)
            if lo <= r["hand"] < hi:
                r["key"] = (seed, r["hand"])
                H[r["hand"]] = r
        hands += list(H.values())
        for line in gzip.open(f"{R}decisions_{seed}.jsonl.gz", "rt"):
            d = json.loads(line)
            if d["hand"] in H:
                d["key"] = (seed, d["hand"])
                decs.append(d)
    return hands, decs


def ci(xs):
    n = len(xs)
    if n < 2:
        return [sum(xs) / max(1, n), None]
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    return [round(m, 4), round(1.96 * sd / math.sqrt(n), 4)]


def exact_eq(hole, opp, board):
    dead = set(hole) | set(opp) | set(board)
    rest = [ID[c] for c in DECK if c not in dead]
    b, h, o = [ID[c] for c in board], [ID[c] for c in hole], [ID[c] for c in opp]
    tot = n = 0
    for run in itertools.combinations(rest, 5 - len(board)):
        full = b + list(run)
        a, c = ev(full + h), ev(full + o)
        tot += 1.0 if a < c else 0.5 if a == c else 0.0
        n += 1
    return tot / n


def is_showdown(r):
    return "f" not in r["action"]


def reached_river(r):
    return r["action"].rstrip("/").count("/") >= 3


def qualifying(r):
    return is_showdown(r) and reached_river(r) and abs(r["winnings"]) >= BIG


def slumbot_reply(d, final):
    """Slumbot's token right after this decision ('' if the hand ended)."""
    rest = final[len(d["prefix"]) + len(d["action"]):].lstrip("/")
    if not rest:
        return ""
    return rest[0]


def section_a(hands, decs, n):
    q = {r["key"]: r for r in hands if qualifying(r)}
    by = {"lost": defaultdict(float), "won": defaultdict(float)}
    cnt = {"lost": 0, "won": 0}
    for r in q.values():
        cnt["lost" if r["winnings"] < 0 else "won"] += 1
    for d in decs:
        r = q.get(d["key"])
        if r is None:
            continue
        side = "lost" if r["winnings"] < 0 else "won"
        if d["action"][0] == "b":
            put = int(d["action"][1:]) - d["my_bet"]
            kind = "own bet/raise (" + d["explain"].get("why", "?") + ")"
        elif d["action"] == "c":
            put = d["to_call"]
            kind = "call (" + d["explain"].get("why", "?") + ")"
        else:
            continue
        by[side][("preflop", "flop", "turn", "river")[d["street"]] + ": " + kind] += put
    out = {"hands": cnt, "net_bb_per_100": round(sum(r["winnings"] for r in q.values()) / n, 1)}
    for side in by:
        tot = sum(by[side].values())
        out[f"chips_in_{side}"] = {k: {"bb_per_100": round(v / n, 1), "share": round(v / tot, 3)}
                                   for k, v in sorted(by[side].items(), key=lambda kv: -kv[1]) if v / tot >= 0.01}
    return out


def section_b(hands, decs, n):
    H = {r["key"]: r for r in hands}
    groups = defaultdict(lambda: {"n": 0, "fold": 0, "call": 0, "raise": 0, "stated": [], "actual_when_cont": [],
                                  "stated_when_cont": [], "size_pot": []})
    for d in decs:
        why = d["explain"].get("why", "")
        if d["street"] == 0 or d["action"][0] != "b" or why not in ("value bet", "value raise"):
            continue
        r = H[d["key"]]
        g = groups[(("flop", "turn", "river")[d["street"] - 1], "BB" if d["me"] == 0 else "BTN")]
        g["n"] += 1
        g["stated"].append(d["explain"]["eq"])
        g["size_pot"].append((int(d["action"][1:]) - d["my_bet"] - d["to_call"]) / max(1, d["pot"] + d["to_call"]))
        rep = slumbot_reply(d, r["action"])
        k = {"f": "fold", "c": "call", "b": "raise"}.get(rep, "call")
        g[k] += 1
        if k != "fold":
            g["actual_when_cont"].append(exact_eq(d["hole"], r["bot_hole"], d["board"]))
            g["stated_when_cont"].append(d["explain"]["eq"])
    out = {}
    for (st, pos), g in sorted(groups.items()):
        out[f"{st} {pos}"] = {
            "n": g["n"], "per_100": round(100 * g["n"] / n, 1),
            "slumbot_fold/call/raise": [round(g[k] / g["n"], 3) for k in ("fold", "call", "raise")],
            "mean_bet_size_pot": round(sum(g["size_pot"]) / g["n"], 2),
            "stated_eq": ci(g["stated"]),
            "stated_eq_when_slumbot_continues": ci(g["stated_when_cont"]),
            "actual_eq_when_slumbot_continues": ci(g["actual_when_cont"]),
        }
    return out


def section_c(hands, decs, n):
    H = {r["key"]: r for r in hands}
    rows = []
    for d in decs:
        if d["street"] != 3 or d["to_call"] == 0 or d["action"] != "c":
            continue
        r = H[d["key"]]
        win = exact_eq(d["hole"], r["bot_hole"], d["board"])
        val = win * (d["pot"] + d["to_call"]) - d["to_call"]
        rows.append((d, win, val))
    if not rows:
        return {}

    def summ(rs):
        return {"n": len(rs), "stated_eq": ci([d["explain"].get("eq", 0) for d, _, _ in rs]),
                "price_req": ci([d["explain"].get("req", 0) for d, _, _ in rs]),
                "actual_win": ci([w for _, w, _ in rs]),
                "call_value_bb_per_100": round(sum(v for _, _, v in rs) / n, 1)}
    out = {"all": summ(rows)}
    out["pot>=50bb"] = summ([x for x in rows if x[0]["pot"] + x[0]["to_call"] >= BIG])
    out["pot<50bb"] = summ([x for x in rows if x[0]["pot"] + x[0]["to_call"] < BIG])
    return out


def pit(d, bot_hole, rng, n=300):
    """Share of hands drawn from L1.1's assumed range (width + board keep) that are weaker now than Slumbot's."""
    ex = d["explain"]
    if not ex.get("widths"):
        return None
    w, keep = ex["widths"][0], (ex.get("keeps") or [1.0])[0]
    board = d["board"]
    dead = set(d["hole"]) | set(board)
    th = board_threshold(board, keep, rng, dead) if keep < 0.999 else None
    b = [ID[c] for c in board]
    actual = ev(b + [ID[c] for c in bot_hole])
    weaker = 0.0
    for _ in range(n):
        h = sample_from_range(w, dead, rng)
        if th is not None:
            for _ in range(30):
                if ev(b + [ID[h[0]], ID[h[1]]]) <= th:
                    break
                h = sample_from_range(w, dead, rng)
        s = ev(b + [ID[h[0]], ID[h[1]]])
        weaker += 1.0 if s > actual else 0.5 if s == actual else 0.0
    return weaker / n


def slumbot_calls_before(d):
    """How many of L1.1's post-flop bets Slumbot called on streets completed before this decision."""
    me, n = d["me"], 0
    for street in d["prefix"].split("/")[1:-1]:
        toks, i = [], 0
        while i < len(street):
            j = i + 1
            if street[i] == "b":
                while j < len(street) and street[j].isdigit():
                    j += 1
            toks.append(street[i:j])
            i = j
        # post-flop seat 0 (big blind) acts first: token t is by seat t % 2
        if toks and toks[-1] == "c":
            last_bet = max(t for t, x in enumerate(toks) if x[0] == "b")
            if last_bet % 2 == me:
                n += 1
    return n


def section_d(hands, decs, n, rng):
    """PIT of Slumbot's hand at L1.1's post-flop decisions, by street and by how Slumbot got there."""
    H = {r["key"]: r for r in hands}
    groups = defaultdict(list)
    for d in decs:
        if d["street"] == 0:
            continue
        r = H[d["key"]]
        if not r["bot_hole"]:
            continue
        p = pit(d, r["bot_hole"], rng)
        if p is None:
            continue
        st = ("flop", "turn", "river")[d["street"] - 1]
        called = slumbot_calls_before(d)
        groups[(st, "facing bet" if d["to_call"] > 0 else "checked to / first")].append(p)
        groups[(st, "Slumbot called " + ("0", "1", "2+")[min(called, 2)] + " of our post-flop bets before this street")].append(p)
        if qualifying(r):
            groups[(st, "qualifying large-pot hands")].append(p)
    return {f"{a}: {b}": {"n": len(v), "mean_pit": ci(v)[0], "share_top_quarter": round(sum(x > .75 for x in v) /
                                                                                         len(v), 3)}
            for (a, b), v in sorted(groups.items())}


def section_e(hands, decs, rng):
    q = {r["key"] for r in hands if qualifying(r)}
    diffs = []
    for d in decs:
        if d["key"] not in q or d["street"] == 0 or "eq" not in d["explain"]:
            continue
        ex = d["explain"]
        big = equity_vs_ranges(d["hole"], d["board"], ex["widths"], 4000, rng, ex.get("keeps"))
        diffs.append(ex["eq"] - big)
    return {"n": len(diffs), "stated_minus_4000_sample": ci(diffs),
            "mean_abs": round(sum(abs(x) for x in diffs) / max(1, len(diffs)), 4)}


def section_f(hands, decs, n):
    H = {r["key"]: r for r in hands}
    out = {}
    for pos, name in ((0, "BB"), (1, "BTN")):
        rs = [r for r in hands if r["me"] == pos]
        out[name] = {"hands": len(rs), "allin_adj_bb_per_100": ci([r["allin_adj"] for r in rs]),
                     "large_pot_river_showdowns": sum(qualifying(r) for r in rs),
                     "large_pot_bb_per_100_of_all_hands": round(sum(r["winnings"] for r in rs if qualifying(r)) /
                                                                n, 1)}
    bb_face = [d for d in decs if d["me"] == 0 and d["street"] == 0 and d["k"] == 0 and d["to_call"] > 0]
    out["BB facing an open"] = {"n": len(bb_face),
                                "fold": round(sum(d["action"] == "f" for d in bb_face) / len(bb_face), 3),
                                "call": round(sum(d["action"] == "c" for d in bb_face) / len(bb_face), 3),
                                "3bet": round(sum(d["action"][0] == "b" for d in bb_face) / len(bb_face), 3)}
    # large-pot losses by how the BB entered
    entry = defaultdict(lambda: [0, 0.0])
    for d in bb_face:
        r = H[d["key"]]
        k = {"f": "fold", "c": "call", "b": "3bet"}[d["action"][0]]
        entry[k][0] += qualifying(r)
        entry[k][1] += r["winnings"] if qualifying(r) else 0
    out["BB large-pot hands by pre-flop entry"] = {k: {"hands": v[0], "bb_per_100": round(v[1] / n, 1)}
                                                   for k, v in entry.items()}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=PARTS, required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    hands, decs = load(a.part)
    n = len(hands)
    rng = random.Random(7)
    res = {"part": a.part, "hands": n, "decisions": len(decs),
           "allin_adj_bb_per_100": ci([h["allin_adj"] for h in hands]),
           "A_money_map": section_a(hands, decs, n), "B_value_bets": section_b(hands, decs, n),
           "C_river_calls": section_c(hands, decs, n), "D_range_pit": section_d(hands, decs, n, rng),
           "E_mc_equity": section_e(hands, decs, rng), "F_position": section_f(hands, decs, n)}
    json.dump(res, open(a.out, "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
