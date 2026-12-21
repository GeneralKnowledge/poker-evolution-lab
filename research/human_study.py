"""Human study analysis and power calculator (grand plan H2), basic version.

Analysis: a CSV with one row per SNG the frozen agent played against people:
    sng_id, session, players, payout_return[, chip_ev_bb]
  session  = a group of SNGs played by the same people in one sitting (pseudonyms only)
  players  = the pseudonyms at the table joined by "+" (never real names)
Reports the mean payout return with two 95% intervals: naive (SNGs independent) and clustered by session
(the same people play many SNGs, so SNGs are not independent), the session-by-session trend (do people learn to
beat it?), and the verdict rule fixed in the grand plan: "stronger than these players" only if the clustered
lower bound is above 1.0 (break-even). No claim about strong unfamiliar players unless the table was drawn
from that stratum.

Power: SNGs needed for a one-sided test of edge `d` (buy-ins) at 80% power, inflated by the design effect
1 + (m - 1) * icc for sessions of m SNGs.

    python research/human_study.py analyse results.csv
    python research/human_study.py power --edge 0.1 --sd 1.13 --session 10 --icc 0.05
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict

Z95, Z80 = 1.96, 0.8416


def analyse(path: str) -> dict:
    rows = list(csv.DictReader(open(path)))
    y = [float(r["payout_return"]) for r in rows]
    n = len(y)
    m = sum(y) / n
    sd = math.sqrt(sum((v - m) ** 2 for v in y) / max(1, n - 1))
    naive = [m - Z95 * sd / math.sqrt(n), m + Z95 * sd / math.sqrt(n)]
    by = defaultdict(list)
    for r, v in zip(rows, y):
        by[r["session"]].append(v)
    g = len(by)
    # cluster-robust variance of the mean (CR1): sum over sessions of (sum of residuals)^2 / n^2, x g/(g-1)
    v_cl = sum(sum(v - m for v in vs) ** 2 for vs in by.values()) / n ** 2 * (g / max(1, g - 1))
    cl = [m - Z95 * math.sqrt(v_cl), m + Z95 * math.sqrt(v_cl)]
    order = sorted(by, key=lambda s: min(i for i, r in enumerate(rows) if r["session"] == s))
    trend = [{"session": s, "sngs": len(by[s]), "mean": round(sum(by[s]) / len(by[s]), 3)} for s in order]
    return {"sngs": n, "sessions": g, "mean_payout_return": round(m, 4), "ci95_naive": [round(x, 4) for x in naive],
            "ci95_clustered": [round(x, 4) for x in cl], "session_trend": trend,
            "stronger_than_these_players": cl[0] > 1.0,
            "note": "clustered interval decides; small numbers of sessions make it unreliable (< ~10 sessions)"}


def power(edge: float, sd: float = 1.13, session: int = 1, icc: float = 0.0, alpha_z: float = 1.645) -> dict:
    n0 = ((alpha_z + Z80) * sd / edge) ** 2
    deff = 1 + (session - 1) * icc
    return {"edge": edge, "sd": sd, "sngs_independent": math.ceil(n0), "design_effect": round(deff, 3),
            "sngs_needed": math.ceil(n0 * deff), "hours_at_35_min": round(n0 * deff * 35 / 60, 1)}


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("analyse")
    a1.add_argument("csv")
    a2 = sub.add_parser("power")
    a2.add_argument("--edge", type=float, required=True)
    a2.add_argument("--sd", type=float, default=1.13)
    a2.add_argument("--session", type=int, default=1)
    a2.add_argument("--icc", type=float, default=0.0)
    a = ap.parse_args()
    print(json.dumps(analyse(a.csv) if a.cmd == "analyse" else power(a.edge, a.sd, a.session, a.icc), indent=1))


if __name__ == "__main__":
    main()
