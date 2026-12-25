"""W4: same-state diagnostics of the fair oracle from its decision logs (W4_LOG rows, one per oracle decision).

Per field: equity error vs the true-card equity for L1.1's own estimate and for the fair posterior (MAE, signed
bias), the posterior's information gain on the true hand (log2 p_true minus log2 of a uniform over the unblocked
candidates; first opponent only in multiway spots), and how often replaying the true hand reproduces the
opponent's actual actions (mean per-step match rate over 8 replays; 1.0 = the program is reproduced exactly).

    python research/w4_fair_logs.py /home/user/w1/d382 > results/w4/fair_logs_382.txt
"""
import glob
import json
import math
import os
import sys


def main(d, prefix="fairlog"):
    out = {}
    for p in sorted(glob.glob(os.path.join(d, f"{prefix}_*.jsonl"))):
        f = os.path.basename(p)[len(prefix) + 1:-6]
        rows = [json.loads(x) for x in open(p)]
        if not rows:
            continue
        n = len(rows)
        mae_l = sum(abs(r["eq_l11"] - r["eq_true"]) for r in rows) / n
        mae_f = sum(abs(r["eq_fair"] - r["eq_true"]) for r in rows) / n
        bias_l = sum(r["eq_l11"] - r["eq_true"] for r in rows) / n
        bias_f = sum(r["eq_fair"] - r["eq_true"] for r in rows) / n
        gains, rep = [], []
        for r in rows:
            for k, pt in r["p_true"].items():
                if pt:
                    gains.append(math.log2(pt) + math.log2(r["n_cand"][k]))
                rep += r["repro_true"].get(k, [])
        out[f] = {"n": n, "mae_l11": round(mae_l, 3), "mae_fair": round(mae_f, 3), "bias_l11": round(bias_l, 3),
                  "bias_fair": round(bias_f, 3), "info_bits": round(sum(gains) / max(1, len(gains)), 2),
                  "repro": round(sum(rep) / max(1, len(rep)), 3),
                  "fold_share": round(sum(r["action"] == "f" for r in rows) / n, 3)}
        print(f"{f:14s} {out[f]}")
    return out


if __name__ == "__main__":
    os.makedirs("results/w4", exist_ok=True)
    prefix = sys.argv[2] if len(sys.argv) > 2 else "fairlog"
    res = main(sys.argv[1], prefix)
    json.dump(res, open(sys.argv[3] if len(sys.argv) > 3 else "results/w4/fair_logs.json", "w"), indent=1)
