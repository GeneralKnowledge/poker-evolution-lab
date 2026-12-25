"""W1: where L1.1 gains and loses tournament value, over whole tournaments (weakness programme, diagnostic only).

Every hand gets the slot-0 player's luck-removed value:

    v(hand) = change in tournament equity (ICM before -> ICM before the next hand; payout at the end)
              - all-in runout luck - board-card luck - hole-card luck            (research/aivat.py corrections)

The values of a tournament's hands add up to the board+deal AIVAT estimate of its payout minus the buy-in, so any
partition of the hands adds up to the result. Two kinds of partition:

  context (decided before the cards are dealt: stage, players left, position, own depth, field)
      every correction has expectation zero inside each cell, so a cell's sum is an unbiased estimate of the value
      gained or lost in that context.
  line (what the player and the others did: first preflop action, how the hand ended, main opponent)
      accounting only. The line depends on the cards, so a cell also carries the strength of the hands that
      take that line (showdowns look good because you reach them with good hands). Read lines by comparing arms
      on the same deals, not by sign.

Arms are paired by tournament block (same seed, deals and rotations), intervals are normal over blocks.

    PYTHONPATH=. python research/w1_attr.py score --hist /home/user/w1/d381 --seed 381   # caches *.w1.json
    PYTHONPATH=. python research/w1_attr.py report --hist /home/user/w1/d381 --seed 381 --out results/w1/attr_381.json
"""
from __future__ import annotations

import argparse
import glob
import gzip
import json
import math
import os
import random
import sys
from collections import defaultdict
from multiprocessing import Pool

sys.path.insert(0, ".")
from research.aivat import hand_corrections  # noqa: E402
from research.level1_fields import FIELDS  # noqa: E402
from sng.config import SNGConfig  # noqa: E402
from sng.engine import depth_band, derive  # noqa: E402

GROUPS = {"original": ["soft", "competent", "deceptive"],
          "league": ["weak_station", "weak_passive", "weak_lag", "weak_fitfold", "weak_beginner", "weak_mixed"]}


def position(i, m, blinds):
    if m == 2:
        return "HU_BTN" if i == m - 1 else "HU_BB"
    if i == m - 1:
        return "BTN"
    if i == 0:
        return "SB"
    if i == 1:
        return "BB"
    return {m - 2: "CO", m - 3: "HJ"}.get(i, "EP")


def allin_amt(hd, s, amt, street_put):
    return amt >= hd["stacks"][s] - hd["antes"][s]


def first_pre(hd, i):
    """First voluntary preflop action of table index i: fold / limp / check / call / open / raise / shove, with
    'open' = first raise when nobody raised before, 'raise' = re-raise; shove = a raise that puts the stack in."""
    raised = False
    for st, s, k, amt in hd["actions"]:
        if st != 0:
            break
        if s == i:
            if k == "f":
                return "fold_vs_raise" if raised else "fold_first"
            if k == "c":
                if raised:
                    return "call_raise"
                return "check_bb" if hd["blinds"][i] == hd["bb"] else "limp"
            if k == "r":
                if amt >= hd["stacks"][i] - hd["antes"][i]:
                    return "shove_over" if raised else "shove_first"
                return "reraise" if raised else "open"
        if k == "r":
            raised = True
    return "none"  # everyone folded to the big blind, or already all in from blinds


def ending(hd, i):
    """How the hand ended for table index i."""
    last_fold_street = None
    for st, s, k, amt in hd["actions"]:
        if s == i and k == "f":
            last_fold_street = st
    if last_fold_street is not None:
        return ["folded_pre", "folded_flop", "folded_turn", "folded_river"][last_fold_street]
    if any(hd["showdown"]) and hd["showdown"][i]:
        res = "won" if hd["payoffs"][i] > 0 else "lost" if hd["payoffs"][i] < 0 else "split"
        street = 0
        for st, *_ in hd["actions"]:
            street = max(street, st)
        allin = bool(hd["allin_adj"][i] != hd["payoffs"][i]) or len(hd["board"]) > 0 and street < 3
        return f"showdown_{res}" + ("_allin" if allin else "")
    street = max([st for st, *_ in hd["actions"]] or [0])
    return ["uncontested_pre", "uncontested_flop", "uncontested_turn", "uncontested_river"][street]


def main_opponent(hd, i, agents):
    """The program of the entrant whose chips moved most against table index i in this hand."""
    p = hd["payoffs"]
    if p[i] == 0:
        return "none"
    others = [j for j in range(len(p)) if j != i]
    j = min(others, key=lambda j: p[j]) if p[i] > 0 else max(others, key=lambda j: p[j])
    return agents[hd["entrants"][j]]


def score_file(path):
    """Per tournament: list of hand rows for entrant 0 (cached next to the history)."""
    out_p = path + ".w1.json"
    if os.path.exists(out_p):
        return out_p
    rows = []
    with gzip.open(path, "rt") as f:
        for line in f:
            hist = json.loads(line)
            cfg = SNGConfig.from_dict(hist["config"])
            prizes = cfg.prizes()
            n = cfg.entrants
            seat_of = {e: s for s, e in enumerate(hist["seating"])}
            H = hist["hands"]
            locked = {}
            next_place = n
            hands = []
            for k, hd in enumerate(H):
                if 0 in locked:
                    break
                eb = hd["icm_before"][seat_of[0]]
                if 0 in hd["busted"]:
                    ea = hist["payout"][0]
                elif k + 1 < len(H):
                    ea = H[k + 1]["icm_before"][seat_of[0]]
                else:
                    ea = hist["payout"][0]
                rng = random.Random(derive("aivat/1", hist["seed"], hist["t"], hist["rotation"], hd["h"]))
                corr = hand_corrections(hd, prizes, next_place, rng)
                next_place -= len(hd["busted"])
                for e in hd["busted"]:
                    locked[e] = True
                if 0 not in hd["entrants"]:
                    continue
                i = hd["entrants"].index(0)
                m = len(hd["entrants"])
                c = corr[i]
                hands.append({
                    "d": round((ea - eb) / cfg.buy_in, 6),
                    "luck": round((c["allin"] + c["board"] + c["deal"]) / cfg.buy_in, 6),
                    "chips": hd["payoffs"][i] / hd["bb"], "adj": hd["allin_adj"][i] / hd["bb"],
                    "stage": hd["stage"], "left": m, "pos": position(i, m, hd["blinds"]),
                    "depth": depth_band(hd["stacks"][i] / hd["bb"]),
                    "eff": depth_band(min(hd["stacks"][i], max(hd["stacks"][j] for j in range(m) if j != i)) / hd["bb"]),
                    "pre": first_pre(hd, i), "end": ending(hd, i),
                    "opp": main_opponent(hd, i, hist["agents"]),
                    "level": hd["level"],
                })
            rows.append({"t": hist["t"], "rotation": hist["rotation"], "payout": hist["payout"][0],
                         "finish": hist["finish"][0], "hands": hands})
    json.dump(rows, open(out_p + ".part", "w"))
    os.replace(out_p + ".part", out_p)
    return out_p


def load(hist, seed, field, arm):
    p = os.path.join(hist, f"{seed}_{field}_{arm}.jsonl.gz.w1.json")
    return json.load(open(p)) if os.path.exists(p) else None


KEYS = {
    "stage": lambda h: h["stage"],
    "left": lambda h: str(h["left"]),
    "pos": lambda h: h["pos"],
    "depth": lambda h: h["depth"],
    "eff": lambda h: h["eff"],
    "stage_pos": lambda h: f'{h["stage"]}|{h["pos"]}',
    "left_eff": lambda h: f'{h["left"]}|{h["eff"]}',
    "pre": lambda h: h["pre"],
    "end": lambda h: h["end"],
    "pre_end": lambda h: f'{h["pre"]}|{h["end"]}',
    "pos_pre": lambda h: f'{h["pos"]}|{h["pre"]}',
    "left_pre": lambda h: f'{h["left"]}|{h["pre"]}',
    "left_eff_pre": lambda h: f'{h["left"]}|{h["eff"]}|{h["pre"]}',
    "opp": lambda h: h["opp"],
}
CONTEXT = {"stage", "left", "pos", "depth", "eff", "stage_pos", "left_eff"}


def block_sums(rows, key):
    """t -> {cell: mean over rotations of the cell's summed luck-removed value}; also '_total', '_raw'."""
    by_t = defaultdict(list)
    for r in rows:
        by_t[r["t"]].append(r)
    out = {}
    for t, rs in by_t.items():
        acc = defaultdict(float)
        for r in rs:
            for h in r["hands"]:
                v = h["d"] - h["luck"]
                acc[KEYS[key](h)] += v
                acc["_total"] += v
                acc["_n:" + KEYS[key](h)] += 1
            acc["_raw"] += r["payout"] - 1.0
        out[t] = {k: v / len(rs) for k, v in acc.items()}
    return out


def mci(xs):
    n = len(xs)
    if n < 2:
        return [None, None, None]
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    h = 1.96 * sd / math.sqrt(n)
    return [round(m, 4), round(m - h, 4), round(m + h, 4)]


def pooled(per_field):
    """Level 1 pooling: 0.5 x mean(original) + 0.5 x mean(league), per block."""
    ts = set.intersection(*[set(v) for v in per_field.values()])
    out = {}
    for t in ts:
        cells = set()
        for f in per_field:
            cells |= set(per_field[f][t])
        out[t] = {}
        for c in cells:
            o = sum(per_field[f][t].get(c, 0.0) for f in GROUPS["original"]) / 3
            lg = sum(per_field[f][t].get(c, 0.0) for f in GROUPS["league"]) / 6
            out[t][c] = 0.5 * o + 0.5 * lg
    return out


def summarise(bt, bt_ref=None):
    """Cells sorted by mean; with bt_ref, the paired difference (this arm minus ref)."""
    ts = sorted(bt if bt_ref is None else set(bt) & set(bt_ref))
    cells = set()
    for t in ts:
        cells |= {c for c in bt[t] if not c.startswith("_n:")}
        if bt_ref:
            cells |= {c for c in bt_ref[t] if not c.startswith("_n:")}
    res = {}
    for c in cells:
        xs = [bt[t].get(c, 0.0) - (bt_ref[t].get(c, 0.0) if bt_ref else 0.0) for t in ts]
        n = sum(bt[t].get("_n:" + c, 0.0) for t in ts) / len(ts)
        res[c] = {"v": mci(xs), "hands_per_sng": round(n, 2)}
    return dict(sorted(res.items(), key=lambda kv: kv[1]["v"][0] or 0))


def report(a):
    fields = list(FIELDS) + ["t1"]
    arms = ["L1.1", "T1-icm"]
    data = {(f, arm): load(a.hist, a.seed, f, arm) for f in fields for arm in arms}
    out = {"seed": a.seed, "fields": {}, "pooled": {}}
    for key in KEYS:
        per = {arm: {f: block_sums(data[(f, arm)], key) for f in fields if data[(f, arm)]} for arm in arms}
        for f in fields:
            if f not in per["L1.1"]:
                continue
            d = out["fields"].setdefault(f, {})
            d.setdefault("L1.1", {})[key] = summarise(per["L1.1"][f])
            if f in per["T1-icm"]:
                d.setdefault("T1-icm", {})[key] = summarise(per["T1-icm"][f])
                d.setdefault("T1-icm_minus_L1.1", {})[key] = summarise(per["T1-icm"][f], per["L1.1"][f])
        if all(f in per["L1.1"] for f in FIELDS):
            pl = pooled({f: per["L1.1"][f] for f in FIELDS})
            out["pooled"].setdefault("L1.1", {})[key] = summarise(pl)
            if all(f in per["T1-icm"] for f in FIELDS):
                pt = pooled({f: per["T1-icm"][f] for f in FIELDS})
                out["pooled"].setdefault("T1-icm", {})[key] = summarise(pt)
                out["pooled"].setdefault("T1-icm_minus_L1.1", {})[key] = summarise(pt, pl)
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    json.dump(out, open(a.out, "w"), indent=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["score", "report"])
    ap.add_argument("--hist", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.cmd == "score":
        files = sorted(glob.glob(os.path.join(a.hist, f"{a.seed}_*.jsonl.gz")))
        with Pool(a.workers) as p:
            for r in p.imap_unordered(score_file, files):
                print(r, flush=True)
    else:
        report(a)


if __name__ == "__main__":
    main()
