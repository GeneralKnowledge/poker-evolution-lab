"""RP4: exact exploitation-versus-exploitability frontier in heads-up push/fold (diagnostic only).

Game: poker/cfr/pushfold.py (heads-up push/fold NLHE, 169 classes, exact card-removal weights, cached
showdown equities). Everything here is exact given that equity matrix: no seeds, no sampling.

Opponent models: the Weak Player League profiles (poker/agents/weak_league.py), translated into push/fold.
- As the big blind facing an all-in, ProfileAgent calls (or 3-bets, which is a call here) with every hand whose
  preflop_rank >= 1 - max(vpip * 0.6, pfr * 0.3). This is exactly what the agent does: no abstraction.
- As the button, ProfileAgent open-raises the top `pfr` and limps the next hands. Push/fold has no limp, so an
  open raise is read as a push and a limp as a fold. This seat is an ABSTRACTION of the profile.
- beginner = its hand-by-hand mixture of modes (weights as in weak_league.BEGINNER_MODES).
Weak profiles do not change with stack depth; the frontier shows what that costs them.

Exploiter: restricted Nash response (Johanson et al. 2008). With weight w the opponent is the fixed model, with
1 - w it is a free adversary; w = 0 is the equilibrium, w = 1 the best response. Solved with CFR+ (linear
averaging) separately for each seat.

Chip measures (big blinds per hand, per seat and averaged over the two seats):
  gain(w)  = value of the RNR strategy against the model minus the equilibrium's value against the model
  expl(w)  = equilibrium value minus the RNR strategy's value against its own best response
  wrong(w) = gain of the strategy built for model M when the opponent is model M' (adaptation safety)

Payout measures (heads-up match to the end at fixed blinds, total chips T big blinds, start T/2 each):
the heads-up stage of a 50/30/20 SNG is constant-sum and a seat's payout is 0.3 + 0.2 x P(win) of the pool, so
P(win) is the payout. A stack-dependent policy (the chip-game strategy at each effective stack) is scored by an
exact Markov chain over stack states; the payout best response against a model is exact value iteration.
"""
from __future__ import annotations

import argparse
import functools
import json
import os
import time

import numpy as np

from poker.agents.weak_league import BEGINNER_MODES, WEAK
from poker.cfr.pushfold import CLASSES, PushFold, equity_matrix, weights
from poker.strategy.equity import preflop_percentile_table

CACHE = os.path.join(os.path.dirname(__file__), "..", "results", "cfr", "pushfold_equity_5000.json")
PROFILES = ["station", "passive", "lag", "fitfold", "beginner"]
WS = [0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0]
ITERS = 1500


@functools.lru_cache(maxsize=1)
def game_data():
    return weights(), equity_matrix(5000, cache=CACHE)


def _ranks():
    t = preflop_percentile_table()
    return np.array([t[c] for c in CLASSES])


def _profile_pf(p):
    r = _ranks()
    call = (r >= 1 - max(p["vpip"] * 0.6, p["pfr"] * 0.3)).astype(float)
    push = (r >= 1 - p["pfr"]).astype(float)
    return push, call


def model(name: str):
    """(button push probs, big blind call probs) per class for a Weak League profile."""
    if name == "beginner":
        push, call = np.zeros(169), np.zeros(169)
        for w, p in BEGINNER_MODES:
            a, b = _profile_pf(p)
            push += w * a
            call += w * b
        return push, call
    return _profile_pf(WEAK[name])


def rm(r):
    pos = np.maximum(r, 0)
    z = pos.sum(1)
    return np.where(z > 0, pos[:, 0] / np.where(z > 0, z, 1), 0.5)


class Seats:
    """Push/fold at one effective stack, with exact values and best responses for both seats."""

    def __init__(self, S: float):
        W, E = game_data()
        self.g = PushFold(S, E, W)
        self.W = W
        self.pi = W.sum(1) / W.sum()

    # value to the button of push probs x against call probs y
    def v_btn(self, x, y):
        return self.g.value(x, y)

    def br_btn(self, y):  # best button value against call probs y, and the strategy
        u = self.g.button_values(y)
        x = (u > self.g.fold).astype(float)
        return float((self.pi * np.maximum(u, self.g.fold)).sum()), x

    def br_bb(self, x):  # best big-blind value against push probs x, and the strategy
        call, fold, z = self.g.bb_values(x)
        y = (call > fold).astype(float)
        return -self.v_btn(x, y), y

    def rnr_btn(self, yM, w, iters=ITERS):
        """Button RNR: maximise w u(x, yM) + (1-w) u(x, y), y a free big blind."""
        g = self.g
        uM = g.button_values(yM)
        rx, ry = np.zeros((169, 2)), np.zeros((169, 2))
        sx = np.zeros(169)
        for t in range(1, iters + 1):
            x, y = rm(rx), rm(ry)
            up = w * uM + (1 - w) * g.button_values(y)
            u = x * up + (1 - x) * g.fold
            rx[:, 0] = np.maximum(rx[:, 0] + up - u, 0)
            rx[:, 1] = np.maximum(rx[:, 1] + g.fold - u, 0)
            sx += t * x
            x2 = rm(rx)
            call, fold, z = g.bb_values(x2)
            uq = y * call + (1 - y) * fold
            ry[:, 0] = np.maximum(ry[:, 0] + z * (call - uq), 0)
            ry[:, 1] = np.maximum(ry[:, 1] + z * (fold - uq), 0)
        return sx / (iters * (iters + 1) / 2)

    def rnr_bb(self, xM, w, iters=ITERS):
        """Big-blind RNR: maximise w u_bb(y, xM) + (1-w) u_bb(y, x), x a free button."""
        g = self.g
        cM, fM, zM = g.bb_values(xM)
        rx, ry = np.zeros((169, 2)), np.zeros((169, 2))
        sy = np.zeros(169)
        for t in range(1, iters + 1):
            x, y = rm(rx), rm(ry)
            cA, fA, zA = g.bb_values(x)
            uc = w * zM * cM + (1 - w) * zA * cA
            uf = w * zM * fM + (1 - w) * zA * fA
            u = y * uc + (1 - y) * uf
            ry[:, 0] = np.maximum(ry[:, 0] + uc - u, 0)
            ry[:, 1] = np.maximum(ry[:, 1] + uf - u, 0)
            sy += t * y
            y2 = rm(ry)
            up = g.button_values(y2)
            ub = x * up + (1 - x) * g.fold
            rx[:, 0] = np.maximum(rx[:, 0] + up - ub, 0)
            rx[:, 1] = np.maximum(rx[:, 1] + g.fold - ub, 0)
        return sy / (iters * (iters + 1) / 2)


@functools.lru_cache(maxsize=None)
def equilibrium(S: float):
    se = Seats(S)
    x, y, _ = se.g.solve(ITERS)
    return x, y


@functools.lru_cache(maxsize=None)
def rnr(S: float, prof: str, w: float):
    """(button strategy, big-blind strategy) of the RNR at weight w against profile prof."""
    if w == 0.0:
        return equilibrium(S)
    se = Seats(S)
    xM, yM = model(prof)
    if w == 1.0:
        return se.br_btn(yM)[1], se.br_bb(xM)[1]
    return se.rnr_btn(yM, w), se.rnr_bb(xM, w)


def chip_point(S, prof, w, against=None):
    """Chip gain vs a model (default: the one it was built for) and exploitability, per seat, bb/hand."""
    se = Seats(S)
    xe, ye = equilibrium(S)
    x, y = rnr(S, prof, w)
    xM, yM = model(against or prof)
    gain_btn = se.v_btn(x, yM) - se.v_btn(xe, yM)
    gain_bb = -se.v_btn(xM, y) + se.v_btn(xM, ye)
    v_eq_btn = se.v_btn(xe, ye)
    expl_btn = v_eq_btn - (-se.br_bb(x)[0])  # BB best-responds; button value falls
    expl_bb = -v_eq_btn - (-se.br_btn(y)[0])
    return dict(gain_btn=gain_btn, gain_bb=gain_bb, gain=(gain_btn + gain_bb) / 2,
                expl_btn=expl_btn, expl_bb=expl_bb, expl=(expl_btn + expl_bb) / 2)


# ---------------------------------------------------------------- payout: heads-up match at fixed blinds
def _grid(T):
    return np.arange(1, int(round(2 * T)))  # exploiter stack in half big blinds, 1 .. 2T-1


def _policy(T, fn):
    """Per state s (half-bb units) the (push, call) strategy fn(effective stack in bb)."""
    out = {}
    for s in _grid(T):
        eff = min(s, 2 * T - s) / 2
        out[int(s)] = fn(max(eff, 1.0))
    return out


def match_pwin(T, pol_a, pol_b, iters=4000):
    """P(a wins) from every state, a and b stationary stack-dependent policies; a on the button at even hands
    is handled by keeping two value arrays (a on button / b on button)."""
    W, E = game_data()
    n = int(round(2 * T))
    Va, Vb = np.full(n + 1, 0.5), np.full(n + 1, 0.5)  # Va: a on button
    for V in (Va, Vb):
        V[0], V[n] = 0.0, 1.0
    tot = W.sum()
    pre = {}
    for s in range(1, n):
        eff2 = min(s, n - s)
        xa, ya = pol_a[s]
        xb, yb = pol_b[s]
        # a on button: a pushes xa, b calls yb
        pf_a = float((W.sum(1) * (1 - xa)).sum() / tot)
        P_st = float((W * np.outer(xa, 1 - yb)).sum() / tot)
        P_sd = W * np.outer(xa, yb)
        P_win = float((P_sd * E).sum() / tot)
        P_los = float((P_sd * (1 - E)).sum() / tot)
        # b on button: b pushes xb, a calls ya
        pf_b = float((W.sum(1) * (1 - xb)).sum() / tot)
        Q_st = float((W * np.outer(xb, 1 - ya)).sum() / tot)
        Q_sd = W * np.outer(xb, ya)
        Q_bwin = float((Q_sd * E).sum() / tot)
        Q_blos = float((Q_sd * (1 - E)).sum() / tot)
        pre[s] = (eff2, pf_a, P_st, P_win, P_los, pf_b, Q_st, Q_bwin, Q_blos)
    clip = lambda k: min(max(k, 0), n)
    for _ in range(iters):
        nVa, nVb = Va.copy(), Vb.copy()
        for s in range(1, n):
            e, pf_a, P_st, P_win, P_los, pf_b, Q_st, Q_bwin, Q_blos = pre[s]
            # after a hand the button passes: a-on-button state -> Vb next, and vice versa
            nVa[s] = (pf_a * Vb[clip(s - 1)] + P_st * Vb[clip(s + 2)]
                      + P_win * Vb[clip(s + e)] + P_los * Vb[clip(s - e)])
            nVb[s] = (pf_b * Va[clip(s + 1)] + Q_st * Va[clip(s - 2)]
                      + Q_bwin * Va[clip(s - e)] + Q_blos * Va[clip(s + e)])
        d = max(abs(nVa - Va).max(), abs(nVb - Vb).max())
        Va, Vb = nVa, nVb
        if d < 1e-10:
            break
    return Va, Vb


def match_br(T, pol_b, iters=4000, want_policy=False):
    """Payout best response (max P(win)) of a against stationary policy pol_b: exact value iteration."""
    W, E = game_data()
    n = int(round(2 * T))
    Va, Vb = np.full(n + 1, 0.5), np.full(n + 1, 0.5)
    for V in (Va, Vb):
        V[0], V[n] = 0.0, 1.0
    Wi = W / W.sum(1, keepdims=True)
    pi = W.sum(1) / W.sum()
    clip = lambda k: min(max(k, 0), n)
    pre = {}
    for s in range(1, n):
        xb, yb = pol_b[s]
        zb = (W * xb[:, None])  # b pushes class i (rows: b's class), a holds j (cols)
        pre[s] = (min(s, n - s), Wi @ (1 - yb), Wi * yb[None, :], zb)
    for _ in range(iters):
        nVa, nVb = Va.copy(), Vb.copy()
        for s in range(1, n):
            e, p_fold_b, A, zb = pre[s]
            # a on button, class i: fold -> Vb[s-1]; push -> b folds (s+2) or calls (s +- e)
            push = p_fold_b * Vb[clip(s + 2)] + (A * (E * Vb[clip(s + e)] + (1 - E) * Vb[clip(s - e)])).sum(1)
            nVa[s] = float((pi * np.maximum(push, Vb[clip(s - 1)])).sum())
            # b on button: b folds (a gains the small blind, +1); b pushes class i (rows), a holding class j
            # chooses per j: call (a gets s-e when b wins, E[i, j]) or fold (a loses the big blind, -2)
            nf = float((pi * (1 - pol_b[s][0])).sum())
            call = (zb * (E * Va[clip(s - e)] + (1 - E) * Va[clip(s + e)])).sum(0)
            fold = zb.sum(0) * Va[clip(s - 2)]
            nVb[s] = nf * Va[clip(s + 1)] + float(np.maximum(call, fold).sum() / W.sum())
        d = max(abs(nVa - Va).max(), abs(nVb - Vb).max())
        Va, Vb = nVa, nVb
        if d < 1e-10:
            break
    if not want_policy:
        return Va, Vb
    pol = {}
    for s in range(1, n):  # greedy policy of the converged values
        e, p_fold_b, A, zb = pre[s]
        push = p_fold_b * Vb[clip(s + 2)] + (A * (E * Vb[clip(s + e)] + (1 - E) * Vb[clip(s - e)])).sum(1)
        call = (zb * (E * Va[clip(s - e)] + (1 - E) * Va[clip(s + e)])).sum(0)
        fold = zb.sum(0) * Va[clip(s - 2)]
        pol[s] = ((push > Vb[clip(s - 1)]).astype(float), (call > fold).astype(float))
    return Va, Vb, pol


def start_pwin(T, Va, Vb):
    s = int(round(T))  # equal stacks, button alternates: average the two
    return 0.5 * (Va[s] + Vb[s])


def payout_block(T, prof):
    model_pol = _policy(T, lambda S: model(prof))
    eq_pol = _policy(T, lambda S: equilibrium(S))
    base = start_pwin(T, *match_pwin(T, eq_pol, model_pol))
    Va, Vb, br_pol = match_br(T, model_pol, want_policy=True)
    br = start_pwin(T, Va, Vb)
    br_worst = 1 - start_pwin(T, *match_br(T, br_pol))
    rows = []
    for w in WS:
        pol = _policy(T, lambda S, w=w: rnr(S, prof, w))
        pw = start_pwin(T, *match_pwin(T, pol, model_pol))
        worst = 1 - start_pwin(T, *match_br(T, pol))
        rows.append(dict(w=w, pwin_vs_model=pw, gain=pw - base, pwin_vs_br=worst))
    eq_worst = 1 - start_pwin(T, *match_br(T, eq_pol))
    return dict(T=T, profile=prof, eq_pwin_vs_model=base, payout_br_pwin=br, payout_br_gain=br - base, payout_br_pwin_vs_br=br_worst,
                eq_pwin_vs_br=eq_worst, rnr=rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--depths", default="5,8,10,12,15,20")
    ap.add_argument("--match", default="15,30", help="total chips (bb) of the heads-up payout matches")
    ap.add_argument("--out", default="results/rp4/frontier.json")
    a = ap.parse_args()
    t0 = time.time()
    out = {"iters": ITERS, "weights": WS, "profiles": PROFILES,
           "models": {p: {"push_share": float((model(p)[0] * Seats(10).pi).sum()),
                          "call_share": float((model(p)[1] * Seats(10).pi).sum())} for p in PROFILES},
           "chips": [], "wrong_model": [], "payout": []}
    depths = [float(d) for d in a.depths.split(",")]
    for S in depths:
        xe, ye = equilibrium(S)
        se = Seats(S)
        res = se.g.exploitability(xe, ye)
        for prof in PROFILES:
            for w in WS:
                out["chips"].append(dict(S=S, profile=prof, w=w, eq_residual=res, **chip_point(S, prof, w)))
            for w in (0.25, 0.5, 1.0):
                for other in PROFILES:
                    out["wrong_model"].append(dict(S=S, built_for=prof, against=other, w=w,
                                                   **chip_point(S, prof, w, against=other)))
        print(f"S={S} done {time.time() - t0:.0f}s", flush=True)
    for T in [float(t) for t in a.match.split(",")]:
        for prof in PROFILES:
            out["payout"].append(payout_block(T, prof))
            print(f"match T={T} {prof} {time.time() - t0:.0f}s", flush=True)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump(out, open(a.out, "w"), indent=1)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
