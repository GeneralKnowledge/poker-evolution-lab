"""E1-C decision rule (experiments/e1c_prereg.md): pooled payout and per-field tests from e1c_sng.py output."""
import argparse
import json
import math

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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("result")
    ap.add_argument("--out")
    a = ap.parse_args()
    F = json.load(open(a.result))["fields"]
    rep = {"pooled": {}, "field_losses": {}}
    for cand, parts in (("E1-C", ["E1-A", "HU-fix", "E1-B", "ICM0"]), ("E1-B+HU", ["E1-A", "HU-fix", "E1-B"])):
        rep["pooled"][f"{cand} - E1-A"] = pooled(F, f"{cand} - E1-A")
        ps, diffs = {}, {}
        for f in F:
            for part in parts:
                key = f"{cand} - {part}" if part != "E1-A" else f"{cand} - E1-A"
                if key in F[f]["paired"]:
                    d = F[f]["paired"][key]["payout_return"]
                    ps[(f, part)] = p_two(d)
                    diffs[(f, part)] = d["diff"]
        adj = holm(ps)
        rep["field_losses"][cand] = [{"field": f, "vs": part, "diff": diffs[(f, part)], "p_holm": adj[(f, part)]}
                                     for (f, part) in adj if diffs[(f, part)] < 0 and adj[(f, part)] < 0.05]
    # direct pooled contrast
    for f in F:
        F[f]["paired"].setdefault("E1-C - E1-B+HU", F[f]["paired"].get("E1-C - E1-B+HU"))
    rep["pooled"]["E1-C - E1-B+HU"] = pooled(F, "E1-C - E1-B+HU")
    ok = {c: rep["pooled"][f"{c} - E1-A"]["ci95"][0] > 0 and not rep["field_losses"][c] for c in ("E1-C", "E1-B+HU")}
    rep["eligible"] = ok
    c = rep["pooled"]["E1-C - E1-B+HU"]
    if ok["E1-C"] and ok["E1-B+HU"]:
        rep["reference"] = "E1-C" if c["diff"] >= 0 else "E1-B+HU"
    else:
        rep["reference"] = next((k for k in ("E1-C", "E1-B+HU") if ok[k]), "none (E1-A stays)")
    print(json.dumps(rep, indent=1))
    if a.out:
        json.dump(rep, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
