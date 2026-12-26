"""T1-icm short-stack shove attribution, stage 1 (cheap diagnostic; no new games, no seeds).

Question (external review, 2026-12-26): is T1-icm's 3-6-handed first-in shoving a sound strategy or an exploit
of the roster it met? Data: the stored instrument-B histories on seed 9921 (T1-icm vs L1.1, 3v3, 360 SNGs).

For every T1-icm first-in preflop decision with 3-6 players left (everyone before it folded) we take the real
state (stacks, blinds, antes, positions, payouts, T1's hand class) and value SHOVE against FOLD analytically, in
end-of-hand ICM buy-ins, under several models of the players behind:

  topX      every player behind calls with the top X% of hands (5, 10, 20, 35, 60%)
  l11_obs   every player behind calls with the top q%, q = L1.1's observed call rate vs T1 shoves in the same
            bucket (players left x stack band) in these histories
  br_icm    every player behind calls exactly when calling has higher ICM equity than folding against T1-icm's
            observed shove range in that bucket (players left x stack band x callers behind): the "stronger
            calling opponent" that knows how wide T1 shoves

Approximations (stated in the write-up): at most one caller (players after the first caller fold); fold value =
blinds/antes as posted, pot to the big blind; class-level equities from the cached 169x169 matrix with exact
card-removal combo weights between the two hands (no removal from the folded players). Payout variants: the
standard 50/30/20 and 65/35/0, 100/0/0.

    python -m research.t1_shove_attr --hist /mnt/project-files/poker-crossplay/b9921 --out results/t1shove
"""
from __future__ import annotations

import argparse
import collections
import glob
import gzip
import json
import os
import time

import numpy as np

from poker.cfr.pushfold import CLASSES, class_of, equity_matrix, weights
from poker.strategy.icm import icm

CACHE = os.path.join(os.path.dirname(__file__), "..", "results", "cfr", "pushfold_equity_5000.json")
T1 = "sngnet:training/checkpoints/sng_t1_icm.npz"
L11 = "e1b_hu_sc"
TOPS = [0.05, 0.10, 0.20, 0.35, 0.60]
PAYOUTS = {"50/30/20": [0.5, 0.3, 0.2], "65/35/0": [0.65, 0.35, 0.0], "100/0/0": [1.0, 0.0, 0.0]}
CI = {c: i for i, c in enumerate(CLASSES)}

W = weights()
E = equity_matrix(5000, cache=CACHE)
NC = W.sum(1)                                   # combos of each class (with removal vs a fixed hand, ~)
_ALL = np.array([6 if len(c) == 2 else 4 if c.endswith("s") else 12 for c in CLASSES], float)
# strength order: average equity vs a random hand, combo-weighted
_STR = (E * W).sum(1) / W.sum(1)
_ORDER = np.argsort(-_STR)
_CUM = np.cumsum(_ALL[_ORDER]) / 1326.0
PCT = np.empty(169)                             # share of combos at least as strong (0 = best)
PCT[_ORDER] = _CUM


def top_range(x):
    return (PCT <= x + 1e-9).astype(float)


def stack_band(bb):
    return "<=8" if bb <= 8 else "8-12" if bb <= 12 else "12-16" if bb <= 16 else "16-20" if bb <= 20 else ">20"


def strength_band(cls):
    p = PCT[CI[cls]]
    return "top20" if p <= 0.2 else "20-50" if p <= 0.5 else "bottom50"


def behind_order(i, n):
    """Hand-order indices (0 = SB, 1 = BB, then UTG..button) that act after i preflop."""
    return list(range(i + 1, n)) + [0, 1] if i >= 2 else ([1] if i == 0 else [])


def is_allin(h, s, amt):
    return amt >= h["stacks"][s] - h["antes"][s]


class Node:
    __slots__ = ("cls", "i", "n", "T", "ante", "blind", "behind", "act", "bb", "eff", "called_by", "pays", "fold_to")


def extract(paths):
    nodes, l11_resp = [], collections.Counter()
    for p in paths:
        with gzip.open(p, "rt") as f:
            for line in f:
                t = json.loads(line)
                ag = t["agents"]
                pays = t["config"]["payouts"]
                for h in t["hands"]:
                    n = len(h["entrants"])
                    if n < 3:
                        continue
                    # first-in decision of T1: either its first action is the first non-fold, or it folds before any
                    for j, (st, s, k, amt) in enumerate(h["actions"]):
                        if st != 0:
                            break
                        if ag[h["entrants"][s]] != T1:
                            if k != "f":
                                break
                            continue
                        if any(a[2] != "f" for a in h["actions"][:j]):
                            break
                        if s == 1:      # big blind with everyone folded: no decision of interest
                            break
                        nd = Node()
                        nd.cls = class_of(*h["hole"][s])
                        nd.i, nd.n = s, n
                        nd.T = list(h["stacks"])
                        nd.ante = list(h["antes"])
                        nd.blind = list(h["blinds"])
                        nd.behind = behind_order(s, n)
                        nd.act = "a" if k == "r" and is_allin(h, s, amt) else ("r" if k == "r" else k)
                        nd.bb = h["bb"]
                        mx = max(nd.T[b] - nd.ante[b] for b in nd.behind)
                        nd.eff = min(nd.T[s] - nd.ante[s], mx) / h["bb"]
                        nd.pays = pays
                        nd.called_by = None
                        if nd.act == "a":
                            nxt = [a for a in h["actions"][j + 1:] if a[0] == 0]
                            caller = next((a[1] for a in nxt if a[2] != "f"), None)
                            nd.called_by = caller
                            # L1.1 response rates, per responder decision
                            for a in nxt:
                                if a[1] == s:
                                    break
                                if ag[h["entrants"][a[1]]] == L11:
                                    key = (n, stack_band(nd.eff))
                                    l11_resp[key + ("n",)] += 1
                                    if a[2] != "f":
                                        l11_resp[key + ("c",)] += 1
                                        break
                                elif a[2] != "f":
                                    break
                        nodes.append(nd)
                        break
    return nodes, l11_resp


def outcomes(nd, j, prizes):
    """ICM equity of the shover i in: steal, fold, and (win, lose) vs caller j."""
    i, n, T, a, b = nd.i, nd.n, nd.T, nd.ante, nd.blind
    base = [T[k] - a[k] - b[k] for k in range(n)]
    dead_all = sum(a) + sum(b)
    steal = base.copy()
    steal[i] += dead_all
    fold = base.copy()
    fold[1] += dead_all                           # everyone folds to the big blind (approximation)
    out = {"steal": icm(steal, prizes)[i], "fold": icm(fold, prizes)[i]}
    if j is None:
        return out
    m = min(T[i] - a[i], T[j] - a[j])
    pot = sum(a) + sum(b[k] for k in range(n) if k not in (i, j)) + 2 * m
    win = base.copy()
    lose = base.copy()
    win[i] = T[i] - a[i] - m + pot
    win[j] = T[j] - a[j] - m
    lose[j] = T[j] - a[j] - m + pot
    lose[i] = T[i] - a[i] - m
    out["win"], out["lose"] = icm(win, prizes)[i], icm(lose, prizes)[i]
    return out


def caller_br_range(nd, j, prizes, shove_rng):
    """Classes caller j calls with: ICM(call) >= ICM(fold) vs the shover's range (alone, others fold)."""
    i, n, T, a, b = nd.i, nd.n, nd.T, nd.ante, nd.blind
    base = [T[k] - a[k] - b[k] for k in range(n)]
    m = min(T[i] - a[i], T[j] - a[j])
    pot = sum(a) + sum(b[k] for k in range(n) if k not in (i, j)) + 2 * m
    fold = base.copy()
    fold[i] += sum(a) + sum(b)
    win = base.copy(); win[j] = T[j] - a[j] - m + pot; win[i] = T[i] - a[i] - m
    lose = base.copy(); lose[i] = T[i] - a[i] - m + pot; lose[j] = T[j] - a[j] - m
    ef, ew, el = icm(fold, prizes)[j], icm(win, prizes)[j], icm(lose, prizes)[j]
    wr = W * shove_rng[None, :]
    eq = 1 - (wr * E.T).sum(1) / np.maximum(wr.sum(1), 1e-9)   # caller class vs shove range
    return (eq * ew + (1 - eq) * el >= ef).astype(float)


def shove_ev(nd, prizes, ranges):
    """ICM(shove) - ICM(fold) for the shover's actual class; ranges[k] = calling range (169) of behind player k."""
    c = CI[nd.cls]
    o = outcomes(nd, None, prizes)
    p_reach, ev = 1.0, 0.0
    for j in nd.behind:
        r = ranges[j]
        q = (W[c] * r).sum() / W[c].sum()
        if q > 0:
            eq = (W[c] * r * E[c]).sum() / (W[c] * r).sum()
            oj = outcomes(nd, j, prizes)
            ev += p_reach * q * (eq * oj["win"] + (1 - eq) * oj["lose"])
        p_reach *= 1 - q
    ev += p_reach * o["steal"]
    return ev - o["fold"], p_reach


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hist", required=True)
    ap.add_argument("--out", default="results/t1shove")
    a = ap.parse_args()
    t0 = time.time()
    paths = [p for p in glob.glob(os.path.join(a.hist, "9921_*.jsonl.gz"))
             if T1.replace(":", "_").replace("/", "_").replace(".", "_") in p and L11 + "__" in os.path.basename(p)]
    assert len(paths) == 1, paths
    nodes, l11 = extract(paths)
    os.makedirs(a.out, exist_ok=True)

    # 1. T1's first-in policy, 3-6 left
    pol = collections.defaultdict(collections.Counter)
    for nd in nodes:
        pol[(nd.n, stack_band(nd.eff), strength_band(nd.cls))][nd.act] += 1
    # shove range per bucket (players left x stack band x callers behind) -> 169 vector of shove frequency
    srng = collections.defaultdict(lambda: [np.zeros(169), np.zeros(169)])
    for nd in nodes:
        k = (nd.n, stack_band(nd.eff), len(nd.behind))
        srng[k][1][CI[nd.cls]] += 1
        if nd.act == "a":
            srng[k][0][CI[nd.cls]] += 1

    def shove_range(k):
        s, t = srng[k]
        # classes never seen: fill with the bucket's mean shove frequency
        f = np.where(t > 0, s / np.maximum(t, 1), s.sum() / max(t.sum(), 1))
        return f

    l11_rate = {k[:2]: l11[k[:2] + ("c",)] / l11[k[:2] + ("n",)] for k in l11 if k[2] == "n" and l11[k] >= 20}

    rows = []
    br_cache = {}
    for nd in nodes:
        k = (nd.n, stack_band(nd.eff), len(nd.behind))
        row = {"n": nd.n, "behind": len(nd.behind), "band": stack_band(nd.eff), "eff": round(nd.eff, 1),
               "cls": nd.cls, "str": strength_band(nd.cls), "act": nd.act, "pos": nd.i}
        for pname, prizes in PAYOUTS.items():
            for x in TOPS:
                d, pf = shove_ev(nd, prizes, {j: top_range(x) for j in nd.behind})
                row[f"{pname}|top{int(x*100)}"] = d
            q = l11_rate.get((nd.n, stack_band(nd.eff)))
            if q is not None:
                d, pf = shove_ev(nd, prizes, {j: top_range(q) for j in nd.behind})
                row[f"{pname}|l11_obs"] = d
            sr = shove_range(k)
            brr = {j: caller_br_range(nd, j, prizes, sr) for j in nd.behind}
            d, pf = shove_ev(nd, prizes, brr)
            row[f"{pname}|br_icm"] = d
            row[f"{pname}|br_icm_pfold"] = pf
        rows.append(row)
    with gzip.open(os.path.join(a.out, "nodes.jsonl.gz"), "wt") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    summary = {"nodes": len(rows), "secs": round(time.time() - t0, 1), "l11_call_rate": {str(k): round(v, 3)
               for k, v in sorted(l11_rate.items())},
               "policy": {"|".join(map(str, k)): dict(v) for k, v in sorted(pol.items())}}
    json.dump(summary, open(os.path.join(a.out, "summary.json"), "w"), indent=1)
    print(json.dumps({"nodes": len(rows), "secs": summary["secs"]}))


if __name__ == "__main__":
    main()
