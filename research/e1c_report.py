"""E1-C decision rule (experiments/e1c_prereg.md): pooled payout and per-field tests from e1c_sng.py output."""
import argparse
import json
import math
import os

GROUPS = {"original": ["soft", "competent", "deceptive"],
          "league": ["weak_station", "weak_passive", "weak_lag", "weak_fitfold", "weak_beginner", "weak_mixed"]}


def se_of(ci):
    return (ci[1] - ci[0]) / (2 * 1.96)


def pooled(fields, key):
    """0.5 x mean over original fields + 0.5 x mean over league fields (fields independent)."""
    m = v = 0.0
    for g, names in GROUPS.items():
        for f in names:
            d = fields[f]["paired"][key]["payout_return"]
            w = 0.5 / len(names)
            m += w * d["diff"]
            v += (w * se_of(d["ci95"])) ** 2
    s = math.sqrt(v)
    return {"diff": m, "ci95": [m - 1.96 * s, m + 1.96 * s], "z": m / s}


def pooled_blocks(hist, seed, key):
    """Same weights, but pooled per tournament block t first, then the interval over blocks.

    Every field uses the same seed and block indices, so block t shares its card sequence across fields;
    pooling inside each block keeps that cross-field covariance (the independence version above drops it).
    """
    from poker.evaluation.metrics import mean_ci
    from research.slice_margins import payout_blocks
    cand, ref = key.split(" - ")
    tot = None
    for g, names in GROUPS.items():
        for f in names:
            c = payout_blocks(os.path.join(hist, f"{seed}_{f}_{cand}.jsonl.gz"))
            r = payout_blocks(os.path.join(hist, f"{seed}_{f}_{ref}.jsonl.gz"))
            w = 0.5 / len(names)
            d = {t: w * (c[t] - r[t]) for t in c}
            tot = d if tot is None else {t: tot[t] + d[t] for t in tot}
    m, lo, hi = mean_ci([tot[t] for t in sorted(tot)])
    s = (hi - lo) / (2 * 1.96)
    return {"diff": m, "ci95": [lo, hi], "z": m / s if s else float("inf"), "blocks": len(tot)}


def p_two(d):
    z = d["diff"] / max(se_of(d["ci95"]), 1e-12)
    return math.erfc(abs(z) / math.sqrt(2))


def holm(ps):
    order = sorted(ps, key=ps.get)
    out, run = {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (len(ps) - i) * ps[k]))
        out[k] = run
    return out


M = 0.05      # non-inferiority margin, buy-ins per tournament, every field (amendment 1)
DELTA = 0.02  # "meaningful" pooled gain for E1-C over E1-B+HU (amendment 1)


def field_table(F, key):
    return {f: F[f]["paired"][key] for f in F if key in F[f]["paired"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("result")
    ap.add_argument("--out")
    ap.add_argument("--hist", help="history dir: pooled intervals from block-level pooling (keeps cross-field covariance)")
    a = ap.parse_args()
    R = json.load(open(a.result))
    F = R["fields"]
    rep = {"margin": M, "delta": DELTA, "pooled": {}, "fields": {}}
    keys = ["HU-fix - E1-A", "E1-B - E1-A", "ICM0 - E1-A", "E1-B+HU - E1-A", "E1-C - E1-A", "E1-B+HU - HU-fix",
            "E1-B+HU - E1-B", "E1-C - E1-B+HU", "E1-C - HU-fix", "E1-C - E1-B", "E1-C - ICM0"]
    keys = [k for k in keys if all(k in F[f]["paired"] for f in F)]
    for k in keys:
        rep["pooled"][k] = pooled(F, k)
        if a.hist:
            rep.setdefault("pooled_independent", {})[k] = rep["pooled"][k]
            rep["pooled"][k] = pooled_blocks(a.hist, R["seed"], k)
        rep["fields"][k] = {f: {"payout": v["payout_return"], "chip_ev_bb_per_sng": v.get("chip_ev_bb_per_sng")}
                            for f, v in field_table(F, k).items()}
    # Step 1: E1-B+HU as the provisional Level 1 reference
    b = rep["fields"]["E1-B+HU - E1-A"]
    s1 = {"pooled_gain": rep["pooled"]["E1-B+HU - E1-A"]["ci95"][0] > 0,
          "non_inferior_every_field": {f: v["payout"]["ci95"][0] > -M for f, v in b.items()}}
    s1["pass"] = s1["pooled_gain"] and all(s1["non_inferior_every_field"].values())
    # Step 2: E1-C replaces it only if ICM0 adds meaningful value without unacceptable regressions
    c = rep["fields"]["E1-C - E1-B+HU"]
    pc = rep["pooled"]["E1-C - E1-B+HU"]
    s2 = {"pooled_meaningful": pc["ci95"][0] > 0 and pc["diff"] >= DELTA,
          "non_inferior_every_field": {f: v["payout"]["ci95"][0] > -M for f, v in c.items()}}
    s2["pass"] = s2["pooled_meaningful"] and all(s2["non_inferior_every_field"].values())
    # ICM0 as a conditional layer: fields where E1-C beats E1-B+HU (Holm over fields)
    ps = {f: p_two(v["payout"]) for f, v in c.items()}
    adj = holm(ps)
    rep["icm0_helps_fields"] = [f for f in c if c[f]["payout"]["diff"] > 0 and adj[f] < 0.05]
    rep["icm0_hurts_fields"] = [f for f in c if c[f]["payout"]["diff"] < 0 and adj[f] < 0.05]
    rep["step1_e1b_hu"], rep["step2_e1c"] = s1, s2
    if s1["pass"]:
        rep["reference"] = "E1-C" if s2["pass"] else "E1-B+HU"
    else:
        e = rep["fields"]["E1-C - E1-A"]
        ok = rep["pooled"]["E1-C - E1-A"]["ci95"][0] > 0 and all(v["payout"]["ci95"][0] > -M for v in e.values())
        rep["reference"] = "E1-C" if ok else "none (E1-A stays)"
    print(json.dumps({k: rep[k] for k in ("reference", "step1_e1b_hu", "step2_e1c", "icm0_helps_fields",
                                          "icm0_hurts_fields")}, indent=1))
    for k in keys:
        p = rep["pooled"][k]
        print(f"{k:18s} pooled {p['diff']:+.3f} [{p['ci95'][0]:+.3f}, {p['ci95'][1]:+.3f}]  " + "  ".join(
            f"{f.replace('weak_', 'w:')} {v['payout']['diff']:+.3f}[{v['payout']['ci95'][0]:+.2f},{v['payout']['ci95'][1]:+.2f}]"
            for f, v in rep["fields"][k].items()))
    if a.out:
        json.dump(rep, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
