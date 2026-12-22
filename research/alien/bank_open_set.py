"""AX1b: open-set check of the rule-bank read (AX1). The bank holds one rule per KNOWN program, fitted on fit
tournaments. Here each check session is read with a bank that leaves out its own program, so it can only match
the nearest other program. If the bank still helps, it captures shared structure; if it hurts, AX1's rule-bank gain
is a closed-world effect and says nothing about unfamiliar opponents. A third arm adds the pooled rule as a
"none of the above" explanation (prior 1/2), the user's 'don't collapse to one interpretation' idea.

    python -m research.alien.bank_open_set --data /mnt/project-files/poker-p7/o2-9942
"""
from __future__ import annotations

import argparse
import json
import os

import numpy as np

from .data import load
from .fingerprints import _norm, boot, nll, predictive, sessions


def run(data, out, cache, context="coarse_stage", halves="time", exclude=("e1b_hu_sc",)):
    cols = load(data, cache)
    S = sessions(cols, context=context, halves=halves)
    opp = ~np.isin(S["spec"].astype(str), list(exclude))
    fit, chk = (S["split"] == "fit") & opp, (S["split"] == "check") & opp
    n_all = S["n1"] + S["n2"]
    pooled = _norm(n_all[fit].sum(0) + 1.0)
    specs = sorted(np.unique(S["spec"][fit]))
    rules = {sp: _norm(n_all[fit & (S["spec"] == sp)].sum(0) + 2.0 * pooled) for sp in specs}
    base, cnt = nll(np.broadcast_to(pooled, S["n2"][chk].shape), S["n2"][chk])
    closed = {"pi": np.ones(len(specs)) / len(specs), "theta": np.stack([rules[s] for s in specs])}
    vc, _ = nll(predictive(closed, S["n1"][chk]), S["n2"][chk])
    vo = np.zeros_like(vc)
    ve = np.zeros_like(vc)
    spchk = S["spec"][chk]
    per = {}
    for sp in specs:
        mk = spchk == sp
        others = [s for s in specs if s != sp]
        bank = {"pi": np.ones(len(others)) / len(others), "theta": np.stack([rules[s] for s in others])}
        vo[mk], _ = nll(predictive(bank, S["n1"][chk][mk]), S["n2"][chk][mk])
        # escape hatch: the pooled rule as an extra "none of the above" explanation with prior weight 1/2
        esc = {"pi": np.append(np.ones(len(others)) / (2 * len(others)), 0.5),
               "theta": np.concatenate([bank["theta"], pooled[None]])}
        ve[mk], _ = nll(predictive(esc, S["n1"][chk][mk]), S["n2"][chk][mk])
        c = cnt[mk].sum()
        per[sp] = {"closed": round(float((base - vc)[mk].sum() / c), 4), "open": round(float((base - vo)[mk].sum() / c), 4),
                   "open_escape": round(float((base - ve)[mk].sum() / c), 4)}
    res = {"closed_bank_gain": boot(base - vc, cnt, S["t"][chk]), "open_bank_gain": boot(base - vo, cnt, S["t"][chk]),
           "open_escape_gain": boot(base - ve, cnt, S["t"][chk]),
           "per_spec": per}
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, f"ax1b_open_set_{context}_{halves}.json"), "w") as f:
        json.dump(res, f, indent=1)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default="results/alien/ax1")
    ap.add_argument("--cache", default="/tmp/alien_o2_9942.npz")
    a = ap.parse_args()
    r = run(a.data, a.out, a.cache)
    print(json.dumps({k: r[k] for k in ("closed_bank_gain", "open_bank_gain", "open_escape_gain")}))
    for s, v in sorted(r["per_spec"].items(), key=lambda x: x[1]["open"]):
        print(s, v)
