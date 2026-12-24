"""RP4: chip-game exploitability and Weak League results of the frozen agents' push/fold projections
(results/rp4/agents_dev.json from research/rp4_agents.py). Big-blind side is exact; the button side is
reported only for agents that never make a smaller raise at that depth.

    python research/rp4_agent_points.py --agents results/rp4/agents_dev.json --out results/rp4/agent_points_dev.json
"""
from __future__ import annotations

import argparse
import json
import sys

import numpy as np

sys.path.insert(0, ".")
from research.rp4_frontier import PROFILES, Seats, equilibrium, model  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--agents", default="results/rp4/agents_dev.json")
    ap.add_argument("--out", default="results/rp4/agent_points_dev.json")
    a = ap.parse_args()
    d = json.load(open(a.agents))
    out = {}
    for name, v in d.items():
        out[name] = {}
        for S, x in v["depths"].items():
            S = float(S)
            se = Seats(S)
            xe, ye = equilibrium(S)
            push, small, call = (np.array(x[k]) for k in ("push", "small_raise", "call"))
            v_eq = se.v_btn(xe, ye)
            r = {"push_share": float((se.pi * push).sum()), "small_raise_share": float((se.pi * small).sum()),
                 "call_share": float((se.pi * call).sum()),
                 "eq_push_share": float((se.pi * xe).sum()), "eq_call_share": float((se.pi * ye).sum())}
            # big blind: worst case (button best-responds) and vs each Weak League button
            r["expl_bb"] = -v_eq - (-se.br_btn(call)[0])
            r["gain_bb"] = {p: -se.v_btn(model(p)[0], call) + se.v_btn(model(p)[0], ye) for p in PROFILES}
            # value of this call range against the other agents' pushes is filled below
            if r["small_raise_share"] == 0:
                r["expl_btn"] = v_eq - (-se.br_bb(push)[0])
                r["gain_btn"] = {p: se.v_btn(push, model(p)[1]) - se.v_btn(xe, model(p)[1]) for p in PROFILES}
            out[name][str(S)] = r
    # cross: agent A pushing (button, push/fold agents only) against agent B's call range, vs equilibrium BB
    cross = {}
    for A, va in d.items():
        for B, vb in d.items():
            for S in va["depths"]:
                xa = np.array(va["depths"][S]["push"])
                if float(np.array(va["depths"][S]["small_raise"]).sum()) > 0:
                    continue
                se = Seats(float(S))
                xe, ye = equilibrium(float(S))
                yb = np.array(vb["depths"][S]["call"])
                cross[f"{A}|{B}|{S}"] = {"btn_value": se.v_btn(xa, yb),
                                        "bb_loss_vs_eq_call": se.v_btn(xa, yb) - se.v_btn(xa, ye)}
    json.dump({"points": out, "cross": cross}, open(a.out, "w"), indent=1)
    for name in out:
        for S, r in out[name].items():
            g = " ".join(f"{p[:3]}{r['gain_bb'][p]:+.3f}" for p in PROFILES)
            e = f" btn expl {r['expl_btn']:.3f}" if "expl_btn" in r else ""
            print(f"{name:9s} {S:>4s} call {r['call_share']:.2f} (eq {r['eq_call_share']:.2f}) bb expl "
                  f"{r['expl_bb']:.3f} gain_bb {g}{e}")
    for k, c in cross.items():
        A, B, S = k.split("|")
        if A in ("T1-icm", "T1-payout", "ICM0") and B in ("L1.1", "L1.0", "T1-icm"):
            print(k, f"BB loses {c['bb_loss_vs_eq_call']:+.3f} bb/hand vs eq calling")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
