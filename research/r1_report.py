"""R1 report: applies the frozen rule in experiments/r1_robustness_prereg.md to the result files.

    python research/r1_report.py A C > results/r1_report.json
"""
import json
import math
import os
import sys

sys.path.insert(0, ".")
from research.compare_challengers import holm_losses, pooled  # noqa: E402

HELD = [510, 511, 512]
MIN_EXPLOIT_DROP = 100.0
MARGIN = 25.0


def abr(name):
    path = f"results/r1_abr_{name}.json"
    return json.load(open(path))["eval"] if os.path.exists(path) else None


def heldout(arm, vs):
    suffix = {"s48": "", "router": "_router", "e1a": "_e1a"}[vs]
    rows = []
    for s in HELD:
        p = f"results/r1_heldout_{arm}{suffix}_{s}.json"
        if os.path.exists(p):
            rows.append(json.load(open(p)))
    return rows


def board(rows):
    tables = [t for t in rows[0] if t.startswith("H")] if rows else []
    per = {t: pooled([r[t] for r in rows]) for t in tables}
    allrows = [r[t] for r in rows for t in tables]
    m, se = pooled(allrows) if allrows else (float("nan"), float("nan"))
    return {"pooled": m, "ci95": [m - 1.96 * se, m + 1.96 * se], "se": se,
            "per_table": {t: {"mean": a, "ci95": [a - 1.96 * b, a + 1.96 * b]} for t, (a, b) in per.items()},
            "holm_losses": holm_losses(per), "per_seed_table": {f"{r['seed']}/{t}": r[t]["diff_bb_per_100"]
                                                                 for r in rows for t in tables}}


def style(rows):
    keys = ("vpip", "pfr", "fold_to_bet", "fold_freq", "wtsd")
    out = {}
    for who in ("subject", "baseline"):
        vals = [r[t]["style"][who] for r in rows for t in r if t.startswith("H")]
        out[who] = {k: sum(v[k] for v in vals) / len(vals) for k in keys}
    s, b = out["subject"], out["baseline"]
    flag = s["vpip"] < 0.75 * b["vpip"] or s["pfr"] < 0.75 * b["pfr"] or s["fold_to_bet"] > 1.25 * b["fold_to_bet"]
    out["more_passive_flag"] = bool(flag)
    return out


def main():
    ref = abr("s48")
    rm, rse = pooled(ref)
    res = {"rule": "experiments/r1_robustness_prereg.md (frozen) + amendment 1", "s48_exploiter": {
        "pooled": rm, "se": rse, "per_seed": {e["seed"]: e["diff_bb_per_100"] for e in ref}}}
    rt = abr("router")
    if rt:
        m, se = pooled(rt)
        res["router_exploiter"] = {"pooled": m, "se": se, "per_seed": {e["seed"]: e["diff_bb_per_100"] for e in rt}}
    for arm in sys.argv[1:]:
        ex = abr(arm)
        m, se = pooled(ex)
        drop = rm - m
        dse = math.sqrt(se ** 2 + rse ** 2)
        each = all(e["diff_bb_per_100"] < r["diff_bb_per_100"] for e, r in zip(ex, ref))
        exploit_ok = drop > 1.96 * dse and each and drop >= MIN_EXPLOIT_DROP
        h = heldout(arm, "s48")
        out = {"exploiter": {"pooled": m, "se": se, "per_seed": {e["seed"]: e["diff_bb_per_100"] for e in ex}},
               "exploit_drop_vs_s48": {"drop": drop, "se": dse, "z": drop / dse, "lower_on_each_seed": each,
                                       "min_required": MIN_EXPLOIT_DROP, "pass": exploit_ok}}
        if len(h) == len(HELD):
            b = board(h)
            win_ok = b["ci95"][0] > -MARGIN and not b["holm_losses"]
            out["heldout_vs_s48"] = {**b, "margin": -MARGIN, "pass": win_ok}
            out["passivity"] = style(h)
            out["verdict"] = "criterion met" if exploit_ok and win_ok else "not demonstrated"
        else:
            out["verdict"] = "held-out evaluation incomplete"
        for vs in ("router", "e1a"):
            hv = heldout(arm, vs)
            if len(hv) == len(HELD):
                out[f"heldout_vs_{vs}"] = board(hv)
        res[arm] = out
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
