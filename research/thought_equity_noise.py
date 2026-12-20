"""Use the thought records to ask one E1-A question (EXPLORATORY, dev seed 436, not a calibration result).

E1-A estimates equity with 150 Monte Carlo samples and then compares it with the price. If calls are chosen partly
because the noisy estimate came out high, the equity behind calls is biased upwards even when the estimator itself
is unbiased (selection on noise). For every recorded E1-A call/fold facing a bet, re-estimate equity with 4000
samples against the SAME recorded ranges, then re-run the same decision rule with the precise estimate.

    python research/thought_equity_noise.py > results/thought/equity_noise.json
"""
import gzip
import json
import random
import statistics as st
import sys

sys.path.insert(0, ".")
from poker.thought import counterfactual as cf  # noqa: E402
from poker.thought.record import obs_from_raw  # noqa: E402
from poker.strategy.ranges import equity_vs_ranges  # noqa: E402

N = 4000
out = {"status": "EXPLORATORY (dev seed 436); ranges held fixed, so this measures Monte Carlo noise only, "
                 "not whether the ranges themselves are right", "samples_precise": N, "tables": {}}
for table in ("soft", "styles"):
    rows = []
    for line in gzip.open(f"results/thought/sample_e1a_{table}.jsonl.gz", "rt"):
        r = json.loads(line)
        if r["decision"]["action"] not in ("call", "fold") or r["observation"]["to_call_bb"] == 0:
            continue
        est = r["replay"]["est"]
        if "eq" not in est:
            continue
        obs = obs_from_raw(r["replay"]["obs"])
        precise = equity_vs_ranges(obs.hole, obs.board, est["widths"], N, random.Random(11), est.get("keeps"))
        again = cf.e1a(r, eq=precise)["counterfactual"]["action"]
        rows.append({"action": r["decision"]["action"], "eq": est["eq"], "precise": precise, "again": again,
                     "outcome_bb": r["review"]["outcome_bb"]})
    res = {}
    for a in ("call", "fold"):
        xs = [x for x in rows if x["action"] == a]
        if not xs:
            continue
        d = [x["eq"] - x["precise"] for x in xs]
        res[a] = {"n": len(xs), "mean_recorded_eq": round(st.mean(x["eq"] for x in xs), 4),
                  "mean_precise_eq": round(st.mean(x["precise"] for x in xs), 4),
                  "mean_bias_recorded_minus_precise": round(st.mean(d), 4),
                  "bias_se": round(st.stdev(d) / len(d) ** 0.5, 4) if len(d) > 1 else None,
                  "decision_flips_with_precise_eq": sum(x["again"] != a for x in xs)}
    out["tables"][table] = res
print(json.dumps(out, indent=1))
