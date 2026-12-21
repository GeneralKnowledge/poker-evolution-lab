"""Summarise research/disagree.py output under the frozen rule (experiments/disagree_prereg.md).

Unit = one (spot, reference) disagreement. Primary value D = EV(reference action, E1-A continues)
- EV(E1-A action, E1-A continues), bb per decision. Secondary D_own = reference action continued
by the reference itself. Inference clusters by deal (table, seed, deck): all spots dealt from
one deck share cards and opponents.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
from collections import defaultdict

CATS = ["preflop", "sizing", "opponent_model", "equity_noise", "range_narrowing", "multi_street", "single_street"]
REFS = ["sharingan", "fullhouse"]


def load(paths):
    rows, decisions = [], defaultdict(int)
    for p in paths:
        for line in gzip.open(p, "rt"):
            r = json.loads(line)
            if "job" in r:
                decisions[r["job"][0]] += r["decisions"]
            else:
                rows.append(r)
    return rows, decisions


def cluster_mean(items):
    """items: list of (cluster, value). Mean per item, cluster-robust SE."""
    n = len(items)
    if n == 0:
        return None
    m = sum(v for _, v in items) / n
    by = defaultdict(float)
    for c, v in items:
        by[c] += v - m
    g = len(by)
    se = math.sqrt(sum(x * x for x in by.values()) * g / max(1, g - 1)) / n if g > 1 else float("nan")
    return {"n": n, "clusters": g, "mean": m, "se": se, "ci95": [m - 1.96 * se, m + 1.96 * se],
            "z": m / se if se and se == se and se > 0 else 0.0}


def p_two(z):
    return math.erfc(abs(z) / math.sqrt(2))


def holm(tests, alpha=0.05):
    order = sorted(tests, key=lambda k: tests[k]["p"])
    out, m, stop = {}, len(order), False
    for i, k in enumerate(order):
        ok = not stop and tests[k]["p"] <= alpha / (m - i)
        stop = stop or not ok
        out[k] = ok
    return out


def summarise(rows, decisions):
    res = {"decisions": dict(decisions), "spots": len(rows), "refs": {}}
    total_dec = sum(decisions.values())
    for ref in REFS:
        items = [(r, r["per_ref"][ref]) for r in rows if ref in r["per_ref"]]
        cl = lambda r: (r["table"], r["seed"], r["deck"])  # noqa: E731
        rr = {"disagreements": len(items), "rate": len(items) / max(1, total_dec)}
        rr["all"] = cluster_mean([(cl(r), p["d_e1a_cont"][0]) for r, p in items])
        rr["all_own"] = cluster_mean([(cl(r), p["d_own_cont"][0]) for r, p in items])
        verdict = defaultdict(int)
        for _, p in items:
            m, se = p["d_e1a_cont"]
            verdict["ref_better" if m > 2 * se and se > 0 else "e1a_better" if m < -2 * se and se > 0 else "unclear"] += 1
        rr["spot_verdicts"] = dict(verdict)
        rr["by_cat"] = {}
        for c in CATS:
            sub = [(r, p) for r, p in items if p["cat"] == c]
            rr["by_cat"][c] = {
                "d": cluster_mean([(cl(r), p["d_e1a_cont"][0]) for r, p in sub]),
                "d_own": cluster_mean([(cl(r), p["d_own_cont"][0]) for r, p in sub]),
                "by_table": {t: cluster_mean([(cl(r), p["d_e1a_cont"][0]) for r, p in sub if r["table"] == t])
                             for t in sorted({r["table"] for r, _ in sub})},
                "moves": _moves(sub),
            }
        rr["by_table"] = {t: cluster_mean([(cl(r), p["d_e1a_cont"][0]) for r, p in items if r["table"] == t])
                          for t in sorted({r["table"] for r, _ in items})}
        res["refs"][ref] = rr
    tests = {}
    for ref in REFS:
        for c in CATS:
            d = res["refs"][ref]["by_cat"][c]["d"]
            if d and d["n"] >= 20:
                tests[f"{ref}/{c}"] = {"z": d["z"], "p": p_two(d["z"]), "mean": d["mean"]}
    sig = holm(tests)
    for k, t in tests.items():
        t["holm_sig"] = sig[k]
        t["label"] = ("reference better" if t["mean"] > 0 else "E1-A better") if sig[k] else "no established difference"
    res["primary"] = tests
    flags = {}
    for ref in REFS:
        for c in CATS:
            bt = res["refs"][ref]["by_cat"][c]["by_table"]
            pos = [t for t, v in bt.items() if v and v["n"] >= 20 and v["ci95"][0] > 0]
            neg = [t for t, v in bt.items() if v and v["n"] >= 20 and v["ci95"][1] < 0]
            if pos and neg:
                flags[f"{ref}/{c}"] = {"ref_better_at": pos, "e1a_better_at": neg}
    res["style_dependent"] = flags
    return res


def _moves(sub):
    c = defaultdict(lambda: [0, 0.0])
    for r, p in sub:
        key = f"{r['e1a'].split(':')[0]}->{p['action'].split(':')[0]}"
        c[key][0] += 1
        c[key][1] += p["d_e1a_cont"][0]
    return {k: {"n": n, "mean_d": s / n} for k, (n, s) in sorted(c.items(), key=lambda kv: -kv[1][0])}


def fmt(d):
    if not d:
        return "-"
    return f"{d['mean']:+.2f} [{d['ci95'][0]:+.2f}, {d['ci95'][1]:+.2f}] (n={d['n']})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rows, dec = load(a.inputs)
    res = summarise(rows, dec)
    json.dump(res, open(a.out, "w"), indent=1)
    print("decisions", sum(dec.values()), "disagreement rows", len(rows))
    for ref, rr in res["refs"].items():
        print(f"\n== {ref}: {rr['disagreements']} disagreements ({rr['rate']:.1%} of E1-A decisions)")
        print("  all D (ref action, E1-A continues):", fmt(rr["all"]), " own-continuation:", fmt(rr["all_own"]))
        print("  spot verdicts:", rr["spot_verdicts"])
        for c, v in rr["by_cat"].items():
            print(f"  {c:15s} D {fmt(v['d'])}  own {fmt(v['d_own'])}")
        for t, v in rr["by_table"].items():
            print(f"  table {t:12s} {fmt(v)}")
    print("\nprimary (Holm over ref x category):")
    for k, t in sorted(res["primary"].items()):
        print(f"  {k:28s} {t['mean']:+.2f} z={t['z']:+.2f} -> {t['label']}")
    print("style-dependent:", res["style_dependent"])


if __name__ == "__main__":
    main()
