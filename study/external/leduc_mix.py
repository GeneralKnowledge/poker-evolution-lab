"""Leduc: hand-level mixture MIX(c) = play best response to the model with probability c (coin drawn at hand start,
hidden), equilibrium otherwise. For any opponent y, u(MIX, y) = c u(BR, y) + (1 - c) u(EQ, y), so
exploitability(MIX) <= c * exploitability(BR) + (1 - c) * exploitability(EQ): a strategy-level bound.
Scored exactly via the realization-weighted behaviour equivalent. Adds rows to results/leduc_frontier.json.

    ITERS=1000 PEL_P3=../pel-p3 python3 study/external/leduc_mix.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import leduc_frontier as L  # noqa: E402
from poker.cfr.solvers import CFR  # noqa: E402
from poker.cfr.games import CHANCE, TERMINAL  # noqa: E402


def behaviour_mix(p1, p0, c, hero):
    """Behaviour policy equal to: with prob c play p1 for the whole hand, else p0 (Kuhn's theorem)."""
    out = {}

    def rec(i, r1, r0):
        pl, key, legal, ch, probs, util = L.NODES[i]
        if pl == TERMINAL:
            return
        if pl != hero:
            for c_ in ch:
                rec(c_, r1, r0)
            return
        w1, w0 = c * r1, (1 - c) * r0
        acc = out.setdefault(key, [{a: 0.0 for a in legal}, 0.0])
        for a in legal:
            acc[0][a] += w1 * p1[key][a] + w0 * p0[key][a]
        acc[1] += w1 + w0
        for a, c_ in zip(legal, ch):
            rec(c_, r1 * p1[key][a], r0 * p0[key][a])

    rec(0, 1.0, 1.0)
    return {k: ({a: v / z for a, v in d.items()} if z > 0 else {a: 1.0 / len(d) for a in d}) for k, (d, z) in out.items()}


if __name__ == "__main__":
    cfr = CFR(L.G, plus=True)
    for _ in range(2000):
        cfr.iterate()
    eq = cfr.average_policy()
    true_opp = L.bias(eq, fold_scale=0.3, raise_scale=0.5)
    models = {"accurate": true_opp, "wrong": L.bias(eq, fold_scale=2.5, raise_scale=2.0)}
    gv = [L.value(eq, 0), L.value(eq, 1)]
    eq_vs_true = [L.value(L.combine(eq, true_opp, h), h) for h in (0, 1)]
    path = "study/external/results/leduc_frontier.json"
    res = json.load(open(path))
    for cname, model in models.items():
        br = [L.rnr(model, 1.0, h) for h in (0, 1)]
        rows = [r for r in res["conditions"][cname] if r["family"] != "MIX"]
        for c in (0.0, 0.1, 0.25, 0.5, 0.75, 1.0):
            gain = loss = 0.0
            for h in (0, 1):
                pol = behaviour_mix(br[h], eq, c, h)
                gain += L.value(L.combine(pol, true_opp, h), h) - eq_vs_true[h]
                loss += gv[h] - L.worst_case(pol, h)
            rows.append({"family": "MIX", "weight": c, "gain_vs_true": gain / 2, "exploitability": loss / 2})
            print(cname, rows[-1], flush=True)
        res["conditions"][cname] = rows
    json.dump(res, open(path, "w"), indent=1)
