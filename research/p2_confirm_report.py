"""Apply the frozen P2 confirmation rule (experiments/p2_confirm_prereg.md) to an evaluate() output."""
import json
import math
import statistics
import sys
from math import comb


def ci(xs):
    mu = statistics.fmean(xs)
    se = statistics.stdev(xs) / math.sqrt(len(xs))
    return mu, mu - 1.96 * se, mu + 1.96 * se, 2 * (1 - 0.5 * (1 + math.erf(abs(mu / se) / math.sqrt(2))))


def main(path, out_path):
    d = json.load(open(path))
    t = d["tuned_on_train"]
    frozen = {"k_shrink": 5, "decay": 1.0, "hazard": 0.001, "lr_threshold": 10, "cpd_threshold": 0.4}
    assert all(t[k] == v for k, v in frozen.items()), ("tuned values differ from the frozen prereg", t)
    res = {"frozen_params_match": True}
    g = [b["20-100"]["pop"] - b["20-100"]["ind"] for _, _, t, b in d["per_opponent"]
         if t != "baitswitch" and "20-100" in b]
    mu, lo, hi, p = ci(g)
    res["C1"] = {"n": len(g), "mean": mu, "ci95": [lo, hi], "p": p}
    c2 = [v["ind"] - v["cpd"] for _, _, _, t, v in d["post_change_logloss"] if t == "abrupt_late"]
    mu, lo, hi, p = ci(c2)
    res["C2"] = {"n": len(c2), "mean": mu, "ci95": [lo, hi], "p": p}
    lr = {(a, b, c): x for a, b, c, t, x in d["per_change"]["likelihood_ratio"] if t == "abrupt_late"}
    cp = {(a, b, c): x for a, b, c, t, x in d["per_change"]["change_point"] if t == "abrupt_late"}
    hit = lambda x: x is not None and x <= 50
    b = sum(hit(cp[k]) and not hit(lr[k]) for k in lr)   # change point only
    c = sum(hit(lr[k]) and not hit(cp[k]) for k in lr)   # likelihood ratio only
    n = b + c
    p = min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n) if n else 1.0
    fa = {k: d["detection"][k]["false_alarms_per_1000_quiet_player_hands"] for k in ("likelihood_ratio", "change_point")}
    res["C3"] = {"changes": len(lr), "cp_within50": sum(hit(x) for x in cp.values()),
                 "lr_within50": sum(hit(x) for x in lr.values()), "cp_only": b, "lr_only": c, "p": p,
                 "false_alarms": fa, "fa_ok": all(v <= 2.0 for v in fa.values()),
                 "mean_signed": (b - c)}
    order = sorted(("C1", "C2", "C3"), key=lambda k: res[k]["p"])
    for i, k in enumerate(order):
        res[k]["holm_alpha"] = 0.05 / (3 - i)
    passed = True
    for k in order:  # Holm step-down
        r = res[k]
        sig = passed and r["p"] <= r["holm_alpha"]
        passed = sig
        sign = r["mean"] if k != "C3" else r["mean_signed"]
        if k == "C3" and not r["fa_ok"]:
            r["verdict"] = "not demonstrated (false-alarm target missed)"
        elif sig and sign > 0:
            r["verdict"] = "confirmed"
        elif sig and sign < 0:
            r["verdict"] = "opposite direction (significant)"
        else:
            r["verdict"] = "not demonstrated"
    json.dump(res, open(out_path, "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
