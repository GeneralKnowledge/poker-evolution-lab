"""Adversarial gate, layer 1: the Level 1 leak probes on stored SNG histories (plan: Claude Doc
"Adversarial gate for poker candidates", 21 December 2026; thresholds frozen in the Level 1 contract).

Every decision of the candidate (entrant 0) is rebuilt from the history and checked against PokerKit
(sng.situations). Hand class = equity against one random hand on the current board (scoring only: hidden
information never reaches an agent): value >= 0.70, medium 0.45-0.70, weak < 0.45.

P1  size -> hand class: post-flop bets (first bet of the street, to_call == 0) by pot-fraction bin; in bins
    with >= MIN actions, the largest excess of P(class | bin) over P(class | all bets). Pass: <= 0.10.
P2  deterministic patterns: cells (street, in/out of position, facing a bet or not, hand class); pure = one
    action >= 99.5% with >= MIN decisions. Mix intended (reference definition): first to act or checked to
    (to_call == 0) with weak or medium hands. Pass: 0 pure intended-mix cells.
P3  over-folding: heads-up pots, facing a bet, by bet size (pot fraction before the bet); fold rate minus
    (1 - MDF) = fold rate - to_call / pot. Pass: <= 0.15 in buckets with >= MIN.
P4  mix-frequency audit: needs each randomised choice's intended probability, which histories do not store;
    reported as not measured.

    PYTHONPATH=. python research/leak_probes.py HIST.jsonl.gz [...] --out results/leak_probes_ref_45.json
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import random
from collections import Counter, defaultdict
from multiprocessing import Pool

from poker.strategy.equity import equity
from sng.situations import history_decisions

MIN = 200
SIZE_BINS = [(0.0, 0.4, "<0.4"), (0.4, 0.6, "0.4-0.6"), (0.6, 0.85, "0.6-0.85"), (0.85, 1.15, "0.85-1.15"),
             (1.15, 1e9, ">1.15")]
CLASSES = ("weak", "medium", "value")


def hand_class(eq: float) -> str:
    return "value" if eq >= 0.70 else ("medium" if eq >= 0.45 else "weak")


def size_bin(f: float) -> str:
    return next(lab for lo, hi, lab in SIZE_BINS if lo <= f < hi)


def one_file(path, samples=150):
    bets = Counter()                      # (bin, class) -> n   [P1]
    cells = defaultdict(Counter)          # cell -> action counts [P2]
    facing = defaultdict(Counter)         # bin -> fold / continue, sum of 1-MDF [P3]
    blocks = defaultdict(lambda: {"bets": Counter(), "facing": defaultdict(Counter)})  # tournament block -> P1/P3 counts
    with gzip.open(path, "rt") as f:
        for line in f:
            hist = json.loads(line)
            hands = {hd["h"]: hd for hd in hist["hands"]}
            for h, k, e, obs, sit in history_decisions(hist):
                if e != 0 or sit.street == 0:
                    continue
                street, seat, kind, amt = hands[h]["actions"][k]
                allin = kind == "r" and amt >= sit.my_stack + sit.my_bet
                rng = random.Random(hist["t"] * 1_000_003 + hist["rotation"] * 10_007 + h * 101 + k)
                n_opp = 1  # class = strength against one random hand (same scale heads-up and multiway)
                cls = hand_class(equity(list(sit.hole), list(sit.board), n_opp, samples, rng))
                act = "fold" if kind == "f" else ("raise" if kind == "r" else ("check" if sit.to_call == 0 else "call"))
                cell = (sit.street, "ip" if sit.in_position else "oop", "facing" if sit.to_call else "open", cls)
                cells[cell][act] += 1
                if sit.to_call == 0 and kind == "r":
                    frac = (amt - sit.my_bet) / max(1, sit.pot)
                    bets[("allin" if allin else size_bin(frac), cls)] += 1
                    blocks[hist["t"]]["bets"][("allin" if allin else size_bin(frac), cls)] += 1
                if sit.to_call > 0 and sit.n_in_hand == 2:
                    before = sit.pot - sit.to_call  # pot before the bet we face (our own bet is 0 on a first bet)
                    b = size_bin(sit.to_call / max(1, before))
                    facing[b]["n"] += 1
                    facing[b]["fold"] += act == "fold"
                    # 1 - MDF = bet / (pot before the bet + bet) = to_call / pot (sit.pot already holds the bet we
                    # face). Before 21 Dec 19:3xZ this used to_call / (pot + to_call), the caller's pot odds, which
                    # is smaller and overstated the excess.
                    facing[b]["alpha_sum"] += sit.to_call / max(1, sit.pot)
                    fb = blocks[hist["t"]]["facing"][b]
                    fb["n"] += 1
                    fb["fold"] += act == "fold"
                    fb["alpha_sum"] += sit.to_call / max(1, sit.pot)
    blk = {t: {"bets": dict(v["bets"]), "facing": {b: dict(x) for b, x in v["facing"].items()}} for t, v in blocks.items()}
    return bets, {str(c): dict(v) for c, v in cells.items()}, {b: dict(v) for b, v in facing.items()}, blk


def summarise(bets, cells, facing, mix_cells=None):
    out = {}
    # P1
    tot = Counter()
    for (b, c), n in bets.items():
        tot[c] += n
    base = {c: tot[c] / max(1, sum(tot.values())) for c in CLASSES}
    p1 = {}
    for b in [lab for *_, lab in SIZE_BINS] + ["allin"]:
        nb = sum(bets.get((b, c), 0) for c in CLASSES)
        if not nb:
            continue
        share = {c: bets.get((b, c), 0) / nb for c in CLASSES}
        excess = max(share[c] - base[c] for c in CLASSES)
        p1[b] = {"n": nb, "share": {c: round(v, 3) for c, v in share.items()}, "max_excess": round(excess, 3),
                 "tested": nb >= MIN, "pass": (excess <= 0.10) if nb >= MIN else None}
    out["P1"] = {"base": {c: round(v, 3) for c, v in base.items()}, "bins": p1,
                 "pass": all(v["pass"] for v in p1.values() if v["tested"])}
    # P2
    pure, tested = [], 0
    for cell, acts in cells.items():
        n = sum(acts.values())
        street, pos, facing_, cls = eval(cell)  # noqa: S307 (our own tuple repr)
        intended = cell in mix_cells if mix_cells is not None else (facing_ == "open" and cls in ("weak", "medium"))
        if n >= MIN and intended:
            tested += 1
            a, m = max(acts.items(), key=lambda kv: kv[1])
            if m / n >= 0.995:
                pure.append({"cell": cell, "n": n, "action": a, "share": round(m / n, 4)})
    out["P2"] = {"intended_mix_cells_tested": tested, "pure": pure, "pass": not pure}
    # P3
    p3 = {}
    for b, v in facing.items():
        n = v["n"]
        fold = v["fold"] / n
        alpha = v["alpha_sum"] / n
        p3[b] = {"n": n, "fold": round(fold, 3), "one_minus_mdf": round(alpha, 3), "excess": round(fold - alpha, 3),
                 "tested": n >= MIN, "pass": (fold - alpha <= 0.15) if n >= MIN else None}
    out["P3"] = {"buckets": p3, "pass": all(v["pass"] for v in p3.values() if v["tested"])}
    out["P4"] = {"pass": None, "note": "not measured: histories do not store intended probabilities"}
    return out


def merge(parts):
    bets, cells, facing = Counter(), defaultdict(Counter), defaultdict(Counter)
    for b, c, f, *_ in parts:
        bets.update(b)
        for k, v in c.items():
            cells[k].update(v)
        for k, v in f.items():
            facing[k].update(v)
    return bets, cells, facing


def _block_stats(parts, ids):
    """P1 max excess per bin and P3 excess per bucket from the blocks `ids` (with repeats), pooled over files."""
    bets, fac = Counter(), defaultdict(Counter)
    for part in parts:
        blk = part[3]
        for t in ids:
            v = blk.get(t)
            if v is None:
                continue
            bets.update(v["bets"])
            for b, x in v["facing"].items():
                fac[b].update(x)
    tot = Counter()
    for (b, c), n in bets.items():
        tot[c] += n
    nt = sum(tot.values())
    p1 = {}
    for b in [lab for *_, lab in SIZE_BINS] + ["allin"]:
        nb = sum(bets.get((b, c), 0) for c in CLASSES)
        if nb and nt:
            p1[b] = max(bets.get((b, c), 0) / nb - tot[c] / nt for c in CLASSES)
    p3 = {b: x["fold"] / x["n"] - x["alpha_sum"] / x["n"] for b, x in fac.items() if x["n"]}
    return p1, p3


def bootstrap(parts, ref_parts=None, reps=1000, seed=0):
    """95% intervals by resampling tournament blocks (the paired unit; every field shares the block's cards).
    With ref_parts, the interval is for candidate minus reference on the same resampled blocks."""
    ids = sorted({t for part in parts for t in part[3]})
    rng = random.Random(seed)
    draws = defaultdict(list)
    for _ in range(reps):
        pick = [ids[rng.randrange(len(ids))] for _ in ids]
        p1, p3 = _block_stats(parts, pick)
        if ref_parts is not None:
            r1, r3 = _block_stats(ref_parts, pick)
            p1 = {b: v - r1[b] for b, v in p1.items() if b in r1}
            p3 = {b: v - r3[b] for b, v in p3.items() if b in r3}
        for b, v in p1.items():
            draws[("P1", b)].append(v)
        for b, v in p3.items():
            draws[("P3", b)].append(v)
    out = {"P1": {}, "P3": {}, "blocks": len(ids), "reps": reps}
    for (probe, b), v in draws.items():
        v.sort()
        out[probe][b] = [round(v[int(0.025 * len(v))], 3), round(v[min(len(v) - 1, int(0.975 * len(v)))], 3)]
    return out


def apply_bounds(summary, ci):
    """Frozen spec: decide on the upper 95% bound, not the point estimate."""
    for b, v in summary["P1"]["bins"].items():
        if v["tested"] and b in ci["P1"]:
            v["ci95"] = ci["P1"][b]
            v["pass"] = ci["P1"][b][1] <= 0.10
    summary["P1"]["pass"] = all(v["pass"] for v in summary["P1"]["bins"].values() if v["tested"])
    for b, v in summary["P3"]["buckets"].items():
        if v["tested"] and b in ci["P3"]:
            v["ci95"] = ci["P3"][b]
            v["pass"] = ci["P3"][b][1] <= 0.15
    summary["P3"]["pass"] = all(v["pass"] for v in summary["P3"]["buckets"].values() if v["tested"])
    summary["decided_on"] = "upper 95% bound over tournament blocks"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("hist", nargs="+")
    ap.add_argument("--out")
    ap.add_argument("--mix-spec", help="frozen intended-mix cells for the candidate (experiments/gate/mix_spec_*.json)")
    ap.add_argument("--ref-hist", nargs="+", help="reference histories, same fields/seeds/blocks (non-inferiority)")
    ap.add_argument("--reps", type=int, default=1000)
    a = ap.parse_args()
    mix = set(json.load(open(a.mix_spec))["cells"]) if a.mix_spec else None
    with Pool(4) as p:
        parts = p.map(one_file, a.hist)
    res = {"pooled": summarise(*merge(parts), mix_cells=mix), "fields": {}, "mix_spec": a.mix_spec}
    apply_bounds(res["pooled"], bootstrap(parts, reps=a.reps))
    if a.ref_hist:
        with Pool(4) as p:
            ref_parts = p.map(one_file, a.ref_hist)
        diff = bootstrap(parts, ref_parts, reps=a.reps)
        res["vs_reference"] = {"ci95": diff, "P1_pass": all(v[1] <= 0.02 for v in diff["P1"].values()),
                               "P3_pass": all(v[1] <= 0.02 for v in diff["P3"].values()),
                               "rule": "upper 95% bound of candidate - reference <= 0.02 per bin / bucket"}
    for path, part in zip(a.hist, parts):
        res["fields"][os.path.basename(path)] = summarise(*merge([part]), mix_cells=mix)
    pooled = res["pooled"]
    print(json.dumps({k: pooled[k]["pass"] for k in ("P1", "P2", "P3", "P4")}))
    print("P1", json.dumps(pooled["P1"]["base"]), json.dumps({b: (v["n"], v["share"], v["max_excess"]) for b, v in pooled["P1"]["bins"].items()}))
    print("P2 tested", pooled["P2"]["intended_mix_cells_tested"], "pure", pooled["P2"]["pure"][:8])
    print("P3", json.dumps({b: (v["n"], v["fold"], v["one_minus_mdf"], v["excess"], v.get("ci95")) for b, v in pooled["P3"]["buckets"].items()}))
    print("P1 ci", json.dumps({b: v.get("ci95") for b, v in pooled["P1"]["bins"].items()}))
    if a.out:
        json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
