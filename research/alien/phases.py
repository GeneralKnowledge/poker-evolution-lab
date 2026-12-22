"""Alien dev experiment AX2: behavioural phase transitions (hypothesis H-B).

Question: do opponents change strategy abruptly when something crosses a threshold (own stack depth, time in the
tournament, the last hand's result), in a way an average over the tournament hides?

Per opponent spec and driver x, the outcome is 'aggressive' (token S, L or A) at each decision. The spec's own
context rates (data context: street, facing, depth band, heads-up; fitted on fit tournaments) give a baseline
log-odds offset, so a driver only gets credit for what the ordinary context does not already explain. Then three
models of an extra log-odds term f(x), fitted on fit tournaments, scored on check tournaments (mean log loss per
decision vs the offset alone, 95% interval over tournament blocks):
  smooth   cubic polynomial in a monotone transform of x   (gradual change)
  step1    one threshold, two levels                         (one abrupt switch)
  step2    two thresholds, three levels                      (regimes)
A phase transition is supported in dev only if a step model beats smooth on check data, and the threshold is
stable across bootstrap refits.

Known-answer checks: persona:F switches mode at 15 and 40 bb (own stack), scn:switcher3 switches at a hand
number, and the ',fixed' twins switch never; a method that finds thresholds in the twins is finding noise.

Note: the stack-depth driver overlaps the context's depth band (<15, 15-40, 40+). That band is in the offset on
purpose: a threshold found at 15 or 40 bb is then extra sharpness beyond the band rates, and a strong one
elsewhere is new.

    python -m research.alien.phases --data /mnt/project-files/poker-p7/o2-9942 --out results/alien/ax2
"""
from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict

import numpy as np

from .data import load, split_of
from .fingerprints import _coarse

DRIVERS = {
    "stack_bb": lambda c: np.log(np.clip(c["stack_bb"], 0.5, 400)),
    "hand_no": lambda c: np.log1p(c["h"].astype(float)),
    "prev_net_bb": lambda c: np.arcsinh(c["prev_net_bb"] / 5.0),
}
OFFSETS = {
    "coarse": _coarse,
    # position added: the driver cannot borrow the seat's position (the button moves one seat per hand, so last
    # hand's blind loss predicts this hand's seat)
    "coarse_pos": lambda c: _coarse(c) * 6 + c["pos"],
    # depth band removed and position added: lets a stack threshold show up where the band would have hidden it
    "nodepth_pos": lambda c: ((np.minimum(c["street"], 1) * 2 + c["facing"]) * 2 + c["hu"]) * 6 + c["pos"],
}
BACK = {"stack_bb": np.exp, "hand_no": lambda z: np.expm1(z), "prev_net_bb": lambda z: 5.0 * np.sinh(z)}


def _logit(p):
    return np.log(p / (1 - p))


def _fit_logistic(X, y, off, l2=1e-3, iters=30):
    w = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-(X @ w + off)))
        g = X.T @ (p - y) + l2 * w
        H = (X * (p * (1 - p))[:, None]).T @ X + l2 * np.eye(X.shape[1])
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-7:
            break
    return w


def _ll(X, y, off, w):
    p = np.clip(1 / (1 + np.exp(-(X @ w + off))), 1e-9, 1 - 1e-9)
    return y * np.log(p) + (1 - y) * np.log(1 - p)


def _smooth_X(z, mu, sd):
    u = (z - mu) / sd
    return np.stack([u, u ** 2, u ** 3], 1)


def _step_X(z, cuts):
    return np.stack([(z >= c).astype(float) for c in cuts], 1)


def _best_steps(z, y, off, grid, n):
    """Greedy-exhaustive threshold search: 1 cut over grid, or 2 cuts over all grid pairs."""
    best = None
    if n == 1:
        cands = [(c,) for c in grid]
    else:
        cands = [(a, b) for i, a in enumerate(grid) for b in grid[i + 1:]]
    for cuts in cands:
        X = _step_X(z, cuts)
        if (X.sum(0) < 30).any() or ((1 - X).sum(0) < 30).any():
            continue
        w = _fit_logistic(X, y, off)
        ll = _ll(X, y, off, w).sum()
        if best is None or ll > best[0]:
            best = (ll, cuts, w)
    return best


def _boot(diff, blocks, reps=1000, seed=7):
    keys = sorted(set(blocks))
    pos = defaultdict(list)
    for i, b in enumerate(blocks):
        pos[b].append(i)
    bd = np.array([diff[pos[k]].sum() for k in keys])
    bc = np.array([len(pos[k]) for k in keys])
    rng = np.random.default_rng(seed)
    v = sorted(bd[j].sum() / bc[j].sum() for j in (rng.integers(0, len(keys), len(keys)) for _ in range(reps)))
    return [round(float(bd.sum() / bc.sum()) * 1000, 3), round(float(v[25]) * 1000, 3), round(float(v[974]) * 1000, 3)]


def analyse(cols, spec, driver, offset="coarse"):
    m = cols["spec"] == spec
    y = np.isin(cols["token"][m], [3, 4, 5]).astype(float)
    ctx = OFFSETS[offset]({k: cols[k][m] for k in ("street", "facing", "depth", "hu", "pos")})
    fit = np.array([split_of(t) == "fit" for t in cols["t"][m]])
    blocks = cols["t"][m]
    # baseline: the spec's own aggressive rate per context, fitted on fit tournaments
    rate = np.zeros(ctx.max() + 1)
    for c in np.unique(ctx):
        sel = fit & (ctx == c)
        rate[c] = (y[sel].sum() + 1) / (sel.sum() + 2)
    off = _logit(np.clip(rate[ctx], 1e-4, 1 - 1e-4))
    z = DRIVERS[driver](cols)[m]
    zf, yf, of = z[fit], y[fit], off[fit]
    mu, sd = zf.mean(), zf.std() + 1e-9
    grid = np.unique(np.quantile(zf, np.linspace(0.05, 0.95, 19)))
    out = {"decisions": int(m.sum()), "aggr_rate": round(float(y.mean()), 3)}
    chk = ~fit
    base = _ll(np.zeros((chk.sum(), 1)), y[chk], off[chk], np.zeros(1))
    ws = _fit_logistic(_smooth_X(zf, mu, sd), yf, of)
    sm = _ll(_smooth_X(z[chk], mu, sd), y[chk], off[chk], ws)
    out["smooth_gain_mnats"] = _boot(sm - base, blocks[chk])
    for n in (1, 2):
        best = _best_steps(zf, yf, of, grid, n)
        if best is None:
            continue
        _, cuts, w = best
        st = _ll(_step_X(z[chk], cuts), y[chk], off[chk], w)
        out[f"step{n}"] = {"cuts": [round(float(BACK[driver](c)), 2) for c in cuts],
                           "jumps_logodds": [round(float(x), 2) for x in w],
                           "gain_mnats": _boot(st - base, blocks[chk]),
                           "vs_smooth_mnats": _boot(st - sm, blocks[chk])}
    return out


def run(data, out, cache, offset="coarse"):
    cols = load(data, cache)
    specs = np.unique(cols["spec"])
    res = {}
    for spec in sorted(specs):
        if spec == "e1b_hu_sc":
            continue
        res[spec] = {d: analyse(cols, spec, d, offset) for d in DRIVERS}
        print(spec, json.dumps({d: {k: v for k, v in r.items() if k != "decisions"} for d, r in res[spec].items()}),
              flush=True)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, f"ax2_phases_{offset}.json"), "w") as f:
        json.dump(res, f, indent=1)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default="results/alien/ax2")
    ap.add_argument("--cache", default="/tmp/alien_o2_9942.npz")
    ap.add_argument("--offset", default="coarse", choices=sorted(OFFSETS))
    a = ap.parse_args()
    run(a.data, a.out, a.cache, a.offset)
