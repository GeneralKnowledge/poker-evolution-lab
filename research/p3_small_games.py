"""P3.1/P3.2: CFR, CFR+ and external-sampling MCCFR on Kuhn and Leduc, checked against OpenSpiel.

Acceptance (docs/plan_poker_intelligence.md, P3): Kuhn exploitability < 1e-3 and player-0 value within 1e-3 of
-1/18; Leduc CFR+ exploitability < 0.01; MCCFR reaches the same tolerance with its budget reported; our
exploitability equals OpenSpiel's for the same policy.

    python research/p3_small_games.py results/p3_small_games.json
"""
import json
import sys
import time

sys.path.insert(0, ".")
from poker.cfr.exploit import expected_value, exploitability  # noqa: E402
from poker.cfr.games import Kuhn, Leduc  # noqa: E402
from poker.cfr.openspiel_check import openspiel_exploitability  # noqa: E402
from poker.cfr.solvers import CFR, ExternalSamplingMCCFR  # noqa: E402

BUDGET = {"kuhn_poker": {"cfr": 10000, "cfr+": 10000, "es-mccfr": 1_000_000},
          "leduc_poker": {"cfr": 2000, "cfr+": 2000, "es-mccfr": 2_000_000}}


def checkpoints(n):
    out, x = [], 1
    while x < n:
        out.append(x)
        x = int(x * 2) if x < 10 else int(x * 1.6)
    return out + [n]


def openspiel_curve(name, its):
    import pyspiel
    from open_spiel.python.algorithms import cfr, exploitability as ex
    g = pyspiel.load_game(name)
    s = cfr.CFRPlusSolver(g)
    out, done = [], 0
    for c in its:
        while done < c:
            s.evaluate_and_update_policy()
            done += 1
        out.append({"it": c, "exploitability": ex.exploitability(g, s.average_policy())})
    return out


res = {"status": "verification (deterministic except MCCFR, seed 0)", "games": {}}
for G in (Kuhn(), Leduc()):
    gres = {}
    for alg, n in BUDGET[G.name].items():
        s = CFR(G, plus=(alg == "cfr+")) if alg != "es-mccfr" else ExternalSamplingMCCFR(G, seed=0)
        cps = checkpoints(n) if alg != "es-mccfr" else [10 ** k for k in range(2, 7) if 10 ** k <= n] + ([n] if n not in (10 ** 6,) else [])
        curve, done, t0 = [], 0, time.time()
        for c in cps:
            while done < c:
                s.iterate()
                done += 1
            pol = s.average_policy()
            curve.append({"it": c, "exploitability": exploitability(G, pol), "secs": round(time.time() - t0, 1)})
            print(G.name, alg, curve[-1], flush=True)
        pol = s.average_policy()
        gres[alg] = {"iterations": n, "curve": curve, "final_exploitability": curve[-1]["exploitability"],
                     "value_p0": expected_value(G, pol),
                     "openspiel_exploitability_same_policy": openspiel_exploitability(G, pol)}
    gres["openspiel_cfr+_curve"] = openspiel_curve(G.name, [c["it"] for c in gres["cfr+"]["curve"]][:12])
    res["games"][G.name] = gres
k, l = res["games"]["kuhn_poker"], res["games"]["leduc_poker"]
res["acceptance"] = {
    "kuhn_exploitability_lt_1e-3": {a: k[a]["final_exploitability"] < 1e-3 for a in ("cfr", "cfr+", "es-mccfr")},
    "kuhn_value_within_1e-3_of_-1/18": {a: abs(k[a]["value_p0"] + 1 / 18) < 1e-3 for a in ("cfr", "cfr+", "es-mccfr")},
    "leduc_cfr+_lt_0.01": l["cfr+"]["final_exploitability"] < 0.01,
    "leduc_mccfr_lt_0.01": l["es-mccfr"]["final_exploitability"] < 0.01,
    "matches_openspiel": all(abs(g[a]["final_exploitability"] - g[a]["openspiel_exploitability_same_policy"]) < 1e-9
                             for g in (k, l) for a in ("cfr", "cfr+", "es-mccfr")),
}
print(json.dumps(res["acceptance"], indent=1))
json.dump(res, open(sys.argv[1], "w"), indent=1)
