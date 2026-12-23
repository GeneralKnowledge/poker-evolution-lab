"""Frozen-agent cross-play ranking benchmark (instrument B; diagnostic only, never a promotion gate).

Every frozen agent in the roster meets every other one in a three-against-three Sit & Go: lineup
[i, j, i, j, i, j], so each agent sits beside the other on both sides. The SNG runner plays each tournament
block six times (one per seat rotation, same cards hand by hand), so seat and position advantage cancel
inside a block. Every pair uses the SAME seed and therefore the same card sequence per block t (common random
numbers across cells), which also makes the per-agent aggregates paired.

Cell value (payout per seat, buy-ins):  d_ij(t) = mean over rotations of the mean payout of i's three seats - 1.
Total prize is six buy-ins, so d_ji(t) = -d_ij(t) exactly: the matrix is antisymmetric (checked per block).

Outputs (one JSON):
  matrix          M_ij mean and 95% interval over blocks, chips (all-in adjusted bb per seat) beside it
  aggregate       S_i = mean over j != i of M_ij, interval over blocks (primary ranking statistic)
  ranks           bootstrap over blocks (all cells resampled together): median rank, 95% rank interval, P(rank 1)
  vs_champion     M_{i,champion} per agent with Holm-adjusted two-sided p-values; flags agents that beat the
                  champion head-to-head while ranking below it on S
  cycles          triples i>j>k>i whose three cells all have lower bounds above 0 (descriptive, unadjusted)
  nash            maximum-entropy Nash of the antisymmetric meta-game and each agent's payoff against it
                  (Nash averaging; descriptive)
  alpharank       single-population alpha-Rank stationary distribution on 1 + M (descriptive)

    PYTHONPATH=. python research/crossplay.py --seed 360 --blocks 10 --hist /home/user/xplay/dev360 \
        --out results/crossplay/dev360.json

Histories are kept per pair with a provenance sidecar; a rerun reuses a finished pair only if its provenance
matches the code now running (poker.reference.check_reuse), else it refuses.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, ".")
from poker.evaluation.metrics import mean_ci  # noqa: E402
from poker.reference import CURRENT, ProvenanceError, check_reuse, provenance  # noqa: E402
from sng.runner import blocks_from_histories, run_sng  # noqa: E402

# Roster v1 (frozen with the pre-registration). Name -> spec. Every agent here is fixed code (plus a fixed
# checkpoint file where named); none can learn between tournaments beyond its own in-tournament reads.
ROSTER_V1 = {
    "L1.1": "e1b_hu_sc",                                   # current Level 1 reference (champion)
    "L1.0": "e1b_hu",                                      # previous reference (E1-B + heads-up seat fix)
    "E1-A": "mathematical",                                # original mathematical agent
    "E1-B": "e1b:conf,0.4",                                # confidence-aware post-flop calls (PR 17)
    "ICM0": "icm0",                                        # SNG-ICM0 (tournament equity)
    "ICM0-chips": "icm0_chips",                            # the same agent deciding by chips
    "T1-icm": "sngnet:training/checkpoints/sng_t1_icm.npz",       # SNG-T1 PPO, ICM-delta reward
    "T1-payout": "sngnet:training/checkpoints/sng_t1_payout.npz", # SNG-T1 PPO, payout reward
    "PPO-s48": "neural:training/checkpoints/ppo_s48.npz",  # cash-game PPO (held-out cash challenger)
    "M2-aggressive": "style:aggressive",                   # M2 Hall of Fame challenger (cash)
}
CHAMPION = "L1.1"
assert ROSTER_V1[CHAMPION] == CURRENT, "champion must be the current Level 1 reference"


def safe(name: str) -> str:
    return name.replace(":", "_").replace(",", "_").replace("/", "_").replace(".", "_")


def file_sha256(path: str) -> str:
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def spec_provenance(spec: str) -> dict:
    out = provenance(spec)
    base, _, arg = spec.partition(":")
    if base in ("sngnet", "neural"):
        path = arg.split(",")[0]
        out["checkpoint_sha256"] = file_sha256(path)
    return out


def play_pair(a_spec: str, b_spec: str, args) -> str:
    """Play (or reuse) the 3v3 table for one unordered pair; returns the history path."""
    path = os.path.join(args.hist, f"{args.seed}_{safe(a_spec)}__{safe(b_spec)}.jsonl.gz")
    side = path + ".prov.json"
    lineup = [a_spec, b_spec] * 3
    want = {"blocks": args.blocks, "preset": args.preset, "lineup": lineup, "seed": args.seed}
    prov = {"a": spec_provenance(a_spec), "b": spec_provenance(b_spec)}
    if os.path.exists(path):
        rec = json.load(open(side)) if os.path.exists(side) else None
        if rec is None:
            raise ProvenanceError(f"{path}: no provenance sidecar; delete it or rerun")
        for key, spec in (("a", a_spec), ("b", b_spec)):
            check_reuse(rec["prov"][key], spec)
            if rec["prov"][key].get("checkpoint_sha256") != prov[key].get("checkpoint_sha256"):
                raise ProvenanceError(f"{path}: checkpoint changed for {spec}")
        for k, v in want.items():
            if rec.get(k) != v:
                raise ProvenanceError(f"{path}: stored {k} {rec.get(k)!r} != {v!r}")
        return path
    run_sng(lineup, args.seed, args.blocks, cfg=args.preset, workers=args.workers, histories=path + ".part",
            allow_confirm=args.confirm, progress=False)
    json.dump({**want, "prov": prov}, open(side + ".part", "w"), indent=1)
    os.replace(side + ".part", side)
    os.replace(path + ".part", path)
    return path


def pair_blocks(path: str, estimator: str = "raw"):
    """t -> (payout per seat of slots 0/2/4 minus 1, same for slots 1/3/5, chips per seat a, chips per seat b).
    estimator != raw: payout from the RP1 variance-reduced estimator (research/aivat.py; cached corrections)."""
    if estimator != "raw":
        from research.rp1_variance import load
        chips = pair_blocks(path)
        est = load(path)
        return {t: (sum(est[t][estimator][e] for e in (0, 2, 4)) / 3 - 1.0,
                    sum(est[t][estimator][e] for e in (1, 3, 5)) / 3 - 1.0, chips[t][2], chips[t][3])
                for t in est}
    out = {}
    for b in blocks_from_histories(path):
        n = len(b)
        pa = sum(sum(s["payout"][e] for e in (0, 2, 4)) / 3 for s in b) / n
        pb = sum(sum(s["payout"][e] for e in (1, 3, 5)) / 3 for s in b) / n
        ca = sum(sum(s["adj_bb"][e] for e in (0, 2, 4)) / 3 for s in b) / n
        cb = sum(sum(s["adj_bb"][e] for e in (1, 3, 5)) / 3 for s in b) / n
        out[b[0]["t"]] = (pa - 1.0, pb - 1.0, ca, cb)
    return out


def ci(vals) -> dict:
    m, lo, hi = mean_ci(list(vals))
    return {"mean": round(m, 4), "ci95": [round(lo, 4), round(hi, 4)]}


def holm(pvals: dict) -> dict:
    order = sorted(pvals, key=pvals.get)
    out, running = {}, 0.0
    for k, name in enumerate(order):
        running = max(running, min(1.0, (len(order) - k) * pvals[name]))
        out[name] = running
    return out


def two_sided_p(x: np.ndarray) -> float:
    n = len(x)
    se = x.std(ddof=1) / math.sqrt(n)
    if se == 0:
        return 1.0 if x.mean() == 0 else 0.0
    z = abs(x.mean()) / se
    return math.erfc(z / math.sqrt(2))


def ranks_of(scores: np.ndarray) -> np.ndarray:
    """Rank 1 = highest score (ties broken by order, which is measure-zero with real-valued scores)."""
    order = np.argsort(-scores, kind="stable")
    r = np.empty(len(scores), dtype=int)
    r[order] = np.arange(1, len(scores) + 1)
    return r


def maxent_nash(M: np.ndarray) -> np.ndarray:
    """Maximum-entropy Nash equilibrium of the symmetric zero-sum game with antisymmetric payoff M (value 0):
    max H(p) s.t. p >= 0, sum p = 1, (p^T M)_j >= 0 for every j (no column beats p)."""
    from scipy.optimize import minimize
    n = len(M)
    cons = [{"type": "eq", "fun": lambda p: p.sum() - 1.0},
            {"type": "ineq", "fun": lambda p: p @ M - 1e-9}]

    def negent(p):
        q = np.clip(p, 1e-12, 1.0)
        return float((q * np.log(q)).sum())
    best = None
    for start in (np.full(n, 1.0 / n), *np.eye(n)):
        r = minimize(negent, np.clip(start, 1e-6, 1.0) / np.clip(start, 1e-6, 1.0).sum(), method="SLSQP",
                     bounds=[(0.0, 1.0)] * n, constraints=cons, options={"maxiter": 500, "ftol": 1e-12})
        if r.success and (best is None or r.fun < best.fun):
            best = r
    if best is None:  # fall back to an LP equilibrium (feasibility only)
        from scipy.optimize import linprog
        r = linprog(np.zeros(n), A_ub=-M.T, b_ub=np.zeros(n), A_eq=np.ones((1, n)), b_eq=[1.0],
                    bounds=[(0, 1)] * n)
        return r.x
    p = np.clip(best.x, 0.0, None)
    return p / p.sum()


def alpharank(F: np.ndarray, alpha: float = 50.0, m: int = 50) -> np.ndarray:
    """Single-population alpha-Rank (Omidshafiei et al. 2019) with payoff F[i, j] to strategy i against j.
    Fixation of mutant s in resident r with k mutants: f_s(k) - f_r(k), Fermi selection, population m."""
    n = len(F)
    C = np.zeros((n, n))
    eta = 1.0 / (n - 1)
    for r in range(n):
        for s in range(n):
            if s == r:
                continue
            terms, acc = [], 0.0
            for k in range(1, m):
                fs = ((k - 1) * F[s, s] + (m - k) * F[s, r]) / (m - 1)
                fr = (k * F[r, s] + (m - k - 1) * F[r, r]) / (m - 1)
                acc += -alpha * (fs - fr)
                terms.append(acc)
            terms = np.array(terms)
            mx = max(0.0, terms.max())
            rho = math.exp(-mx) / (math.exp(-mx) + np.exp(terms - mx).sum())
            C[r, s] = eta * rho
        C[r, r] = 1.0 - C[r].sum()
    w, v = np.linalg.eig(C.T)
    pi = np.real(v[:, np.argmin(np.abs(w - 1.0))])
    pi = np.abs(pi)
    return pi / pi.sum()


def analyse(names: list[str], cells: dict, ts: list[int], boot: int, seed: int) -> dict:
    """cells[(i, j)] for i < j -> dict t -> (da, db, ca, cb)."""
    n = len(names)
    T = len(ts)
    D = np.zeros((n, n, T))   # payout per seat - 1
    Cc = np.zeros((n, n, T))  # chips per seat (bb), all-in adjusted
    worst_sum = 0.0
    for (i, j), d in cells.items():
        for k, t in enumerate(ts):
            da, db, ca, cb = d[t]
            worst_sum = max(worst_sum, abs(da + db))
            D[i, j, k], D[j, i, k] = da, db
            Cc[i, j, k], Cc[j, i, k] = ca, cb
    M = D.mean(axis=2)
    rep = {"agents": names, "blocks": T, "antisymmetry_max_error": round(worst_sum, 9), "matrix": {}, "chips": {}}
    for i in range(n):
        rep["matrix"][names[i]] = {names[j]: ci(D[i, j]) for j in range(n) if j != i}
        rep["chips"][names[i]] = {names[j]: ci(Cc[i, j]) for j in range(n) if j != i}
    S = D.sum(axis=1) / (n - 1)  # (n, T): diagonal is zero
    rep["aggregate"] = {names[i]: ci(S[i]) for i in range(n)}
    rng = np.random.default_rng(seed)
    R = np.zeros((boot, n), dtype=int)
    for b in range(boot):
        idx = rng.integers(0, T, T)
        R[b] = ranks_of(S[:, idx].mean(axis=1))
    point = ranks_of(S.mean(axis=1))
    rep["ranks"] = {names[i]: {"rank": int(point[i]), "median": float(np.median(R[:, i])),
                               "ci95": [int(np.percentile(R[:, i], 2.5)), int(np.percentile(R[:, i], 97.5))],
                               "p_rank1": round(float((R[:, i] == 1).mean()), 4)} for i in range(n)}
    c = names.index(CHAMPION)
    pv = {names[i]: two_sided_p(D[i, c]) for i in range(n) if i != c}
    adj = holm(pv)
    rep["vs_champion"] = {}
    for i in range(n):
        if i == c:
            continue
        cell = ci(D[i, c])
        rep["vs_champion"][names[i]] = {**cell, "p": round(pv[names[i]], 6), "p_holm": round(adj[names[i]], 6),
                                        "beats_champion": bool(adj[names[i]] < 0.05 and cell["mean"] > 0),
                                        "loses_to_champion": bool(adj[names[i]] < 0.05 and cell["mean"] < 0),
                                        "beats_champion_despite_lower_aggregate":
                                            bool(adj[names[i]] < 0.05 and cell["mean"] > 0 and S[i].mean() < S[c].mean())}
    lo = {(i, j): mean_ci(list(D[i, j]))[1] for i in range(n) for j in range(n) if i != j}
    cyc = []
    for i, j, k in itertools.permutations(range(n), 3):
        if i < j and i < k and lo[(i, j)] > 0 and lo[(j, k)] > 0 and lo[(k, i)] > 0:
            cyc.append([names[i], names[j], names[k]])
    rep["cycles"] = cyc
    p = maxent_nash(M)
    rep["nash"] = {"mass": {names[i]: round(float(p[i]), 4) for i in range(n)},
                   "payoff_vs_nash": {names[i]: round(float(M[i] @ p), 4) for i in range(n)}}
    pi = alpharank(1.0 + M)
    rep["alpharank"] = {"alpha": 50.0, "m": 50, "pi": {names[i]: round(float(pi[i]), 4) for i in range(n)}}
    return rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, required=True, help="tournament blocks per pair (x6 rotations)")
    ap.add_argument("--hist", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--preset", default="standard")
    ap.add_argument("--boot", type=int, default=2000)
    ap.add_argument("--confirm", action="store_true", help="pre-registered run on a confirm seed (clean checkout)")
    ap.add_argument("--only", nargs="*", help="subset of roster names (smoke tests)")
    ap.add_argument("--estimator", default="raw", choices=["raw", "allin", "board", "deal"],
                    help="primary payout statistic; non-raw computes RP1 corrections (cached) and also reports raw")
    a = ap.parse_args()
    roster = {k: v for k, v in ROSTER_V1.items() if not a.only or k in a.only}
    names = list(roster)
    if a.confirm and spec_provenance(CURRENT)["dirty"]:
        raise ProvenanceError("pre-registered runs need a clean checkout")
    os.makedirs(a.hist, exist_ok=True)
    cells, paths = {}, {}
    pairs = list(itertools.combinations(range(len(names)), 2))
    for k, (i, j) in enumerate(pairs, 1):
        paths[(i, j)] = play_pair(roster[names[i]], roster[names[j]], a)
        cells[(i, j)] = pair_blocks(paths[(i, j)])
        da = np.mean([v[0] for v in cells[(i, j)].values()])
        print(f"[{k}/{len(pairs)}] {names[i]:>13s} v {names[j]:<13s} {da:+.3f}", flush=True)
    ts = sorted(set.intersection(*(set(c) for c in cells.values())))
    assert len(ts) == a.blocks, f"expected {a.blocks} blocks, have {len(ts)}"
    rep = {"instrument": "B frozen-agent cross-play ranking v1", "seed": a.seed, "preset": a.preset,
           "roster": roster, "champion": CHAMPION, "format": "3v3 alternating seats, 6 rotations per block",
           "estimator": a.estimator, "provenance": {k: spec_provenance(v) for k, v in roster.items()}}
    if a.estimator != "raw":
        from research.aivat import PARAMS
        from research.rp1_variance import corrections
        corrections(sorted(paths.values()), a.workers)
        rep["aivat_params"] = PARAMS
        rep["raw"] = analyse(names, cells, ts, a.boot, a.seed)
        cells = {ij: pair_blocks(p, a.estimator) for ij, p in paths.items()}
    rep.update(analyse(names, cells, ts, a.boot, a.seed))
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    json.dump(rep, open(a.out, "w"), indent=1)
    print(json.dumps({"aggregate": rep["aggregate"], "ranks": rep["ranks"], "vs_champion": rep["vs_champion"],
                      "cycles": rep["cycles"], "nash": rep["nash"]["mass"], "alpharank": rep["alpharank"]["pi"],
                      "antisymmetry_max_error": rep["antisymmetry_max_error"]}, indent=1))


if __name__ == "__main__":
    main()
