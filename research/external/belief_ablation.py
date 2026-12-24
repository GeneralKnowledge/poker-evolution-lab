"""Belief ablation + richer likelihood + X2 counterfactual split (read-only; L1.1 unchanged).

Follows the user's review of X1/X2 (2026-12-24 20:03Z). Arms, all with the same preflop prior (L1.1's width) and the
same 5% uniform floor, fixed in this file before the held-out look:

  A0 scalar      L1.1's width + keep range (frozen reference)
  A1 prior       hand-level prior, no action updates (representation alone)
  A2 made        updates on Slumbot's responses to bets, feature = made-hand percentile now (no potential, no
                 board features); rate-matched slope 8, tremble 0.05 (action conditioning alone)
  A3 generic     X1 frozen arm: potential-aware strength, rate-matched slope 8, tremble 0.05 (belief_params.json)
  A4 no-tremble  A3 with tremble 0 (protection against misspecification)
  A5 fitted      Slumbot-SPECIFIC likelihood: logistic models fitted on dev to Slumbot's real responses (its cards
                 are revealed on every hand): P(continue) and P(raise | continue) from made-hand percentile,
                 potential-aware strength, draw potential, flush / straight draw flags, blockers (board flush suit,
                 its ace, top board rank), texture (paired, 3+ suited, connected), bet size, street, check-raise
                 context, and three interactions; tremble 0.05.

A1-A4 use only Slumbot's continue frequencies (what any opponent model can count), so they are the GENERAL model;
A5 is opponent-specific and says nothing about unfamiliar opponents.

Metrics. X1 primary: log loss of Slumbot's real hand at every L1.1 post-flop decision. Calibration diagnostics:
PIT (no showdown selection here: Slumbot's cards are revealed on every hand, folds included) and, for A5, the
action log loss of its continue prediction vs the cell base rate. X2, for L1.1's river value bets, three parts kept
apart:
  (i)   immediate: equity against the hands that continue against the bet, predicted vs actual (bets Slumbot
        continued against);
  (ii)  one-street counterfactual check vs bet. After a check by the button the hand goes to showdown. After a
        check by the big blind Slumbot bets with P(bet | hand) (a logistic fitted on dev to Slumbot's river
        decisions after a check), sized at its dev median, and L1.1 continues with a belief-based rule (call iff
        equity vs the betting range >= the price). Flip rule: bet only if EV(bet) > EV(check with continuation),
        both under the arm's belief. Value of each flip estimated with Slumbot's real hand: expected check line
        given its real cards minus the real result of the bet line;
  (iii) realised: check-down with the real cards minus the real result (the earlier X2 number), reported apart.

    python -m research.external.belief_ablation fit --out results/external/slumbot/belief_ablation_params.json
    python -m research.external.belief_ablation eval --part holdout \
        --params results/external/slumbot/belief_ablation_params.json --out results/external/slumbot/ablation_holdout.json
"""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict

import numpy as np

from . import belief_x1x2 as X
from .river_diag import load, slumbot_calls_before, slumbot_reply, exact_eq

ARMS = ["A0_scalar", "A1_prior", "A2_made", "A3_generic", "A4_no_tremble", "A5_fitted"]
RANKS = "23456789TJQKA"


# ---------------------------------------------------------------- events with context
def events(action, me):
    """Slumbot's post-flop actions: dict(street, kind, facing_frac, checked_before, ctx)."""
    out, pot = [], 0
    for st, s in enumerate(action.split("/")):
        toks, i = [], 0
        while i < len(s):
            j = i + 1
            if s[i] == "b":
                while j < len(s) and s[j].isdigit():
                    j += 1
            toks.append(s[i:j])
            i = j
        contrib = {1: 50, 0: 100} if st == 0 else {0: 0, 1: 0}
        first = 1 if st == 0 else 0
        checked = {0: False, 1: False}
        for t, tok in enumerate(toks):
            seat = first if t % 2 == 0 else 1 - first
            other = 1 - seat
            facing = contrib[other] - contrib[seat]
            if st >= 1 and seat != me:
                if facing > 0:
                    frac = facing / max(1, pot + contrib[seat] + contrib[other] - facing)
                    kind = "f" if tok == "f" else ("r" if tok[0] == "b" else "c")
                    out.append({"st": st, "kind": kind, "frac": frac, "xr": checked[seat], "tok": tok})
                else:
                    out.append({"st": st, "kind": "b" if tok[0] == "b" else "k", "frac": None, "xr": False,
                                "ctx": "first" if t == 0 else "after_check", "tok": tok,
                                "bet_frac": (int(tok[1:]) / max(1, pot)) if tok[0] == "b" else None})
            if tok == "k":
                checked[seat] = True
            if tok == "c":
                contrib[seat] = contrib[other]
            elif tok[0] == "b":
                contrib[seat] = int(tok[1:])
        pot += contrib[0] + contrib[1]
    return out


# ---------------------------------------------------------------- hand features
_feat_cache: dict = {}


def _straight_outs(ranks):
    """Number of rank values that would complete a straight (0 if there is one already)."""
    vals = [RANKS.index(r) + 2 for r in ranks]  # 2..14

    def has(vs):
        bits = 0
        for v in vs:
            bits |= 1 << v
            if v == 14:
                bits |= 1 << 1  # wheel ace
        return any((bits >> lo) & 0b11111 == 0b11111 for lo in range(1, 11))
    if has(vals):
        return 0
    return sum(1 for v in range(2, 15) if v not in vals and has(vals + [v]))


def features(board):
    """(1326, F) feature matrix for every hole pair on this board (context-free parts)."""
    key = tuple(board)
    if key in _feat_cache:
        return _feat_cache[key]
    made = X.percentile(board)
    pa = X.strength(board)
    suits = defaultdict(int)
    for c in board:
        suits[c[1]] += 1
    fsuit, fcount = max(suits.items(), key=lambda kv: kv[1])
    top = max(board, key=lambda c: RANKS.index(c[0]))[0]
    branks = [RANKS.index(c[0]) for c in board]
    paired = float(len(set(branks)) < len(branks))
    connected = float(sum(1 for a in set(branks) for b in set(branks) if 0 < b - a <= 2) >= 2)
    river = len(board) == 5
    F = np.zeros((len(X.HOLES), 12))
    for i, (a, b) in enumerate(X.HOLES):
        fd = sd_o = sd_g = 0.0
        if not river:
            for s, n in suits.items():
                if n + (a[1] == s) + (b[1] == s) == 4 and (a[1] == s or b[1] == s):
                    fd = 1.0
            outs = _straight_outs([c[0] for c in board] + [a[0], b[0]])
            sd_o = float(outs >= 2)
            sd_g = float(outs == 1)
        fblk = float(fcount >= 3 and (a[1] == fsuit or b[1] == fsuit))
        nblk = float(fcount >= 3 and (a == "A" + fsuit or b == "A" + fsuit))
        tblk = float(a[0] == top or b[0] == top)
        F[i] = [made[i], pa[i], pa[i] - made[i], fd, sd_o, sd_g, fblk, nblk, tblk, paired, float(fcount >= 3),
                connected]
    if len(_feat_cache) > 20000:
        _feat_cache.clear()
    _feat_cache[key] = F
    return F


def design(F, st, frac, xr):
    """Add context and interactions; returns (n, D)."""
    n = F.shape[0]
    size = np.full(n, min(frac, 3.0))
    cols = [np.ones(n), F, size[:, None], np.full((n, 1), float(st == 2)), np.full((n, 1), float(st == 3)),
            np.full((n, 1), float(xr)), (F[:, 0] * size)[:, None], (F[:, 1] * F[:, 9])[:, None],
            (F[:, 0] * F[:, 10])[:, None]]
    return np.column_stack([c if c.ndim == 2 else c[:, None] for c in cols])


def fit_logit(Xm, y, l2=1.0, iters=50):
    w = np.zeros(Xm.shape[1])
    for _ in range(iters):
        p = X.sig(Xm @ w)
        g = Xm.T @ (p - y) + l2 * w
        H = (Xm * (p * (1 - p))[:, None]).T @ Xm + l2 * np.eye(len(w))
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-8:
            break
    return w


# ---------------------------------------------------------------- beliefs per arm
def boards_of(board_full):
    return {1: board_full[:3], 2: board_full[:4], 3: board_full[:5]}


def belief(arm, d, board_full, P):
    dead = X.dead_mask(d["hole"] + d["board"])
    ex = d["explain"]
    if arm == "A0_scalar":
        return X.l11_range(ex["widths"][0], (ex.get("keeps") or [1.0])[0], d["board"], dead)
    b = X.prior(ex["widths"][0], dead)
    if arm == "A1_prior":
        return b
    bds = boards_of(board_full)
    for e in events(d["prefix"], d["me"]):
        if e["frac"] is None:
            continue
        b = b * lik(arm, b, bds[e["st"]], e, P)
        b[dead] = 0
        b /= b.sum()
    return b


def lik(arm, b, bd, e, P):
    kind = e["kind"]
    if arm == "A5_fitted":
        D = design(features(bd), e["st"], e["frac"], e["xr"])
        pc = X.sig(D @ np.array(P["w_cont"]))
        pr = pc * X.sig(D @ np.array(P["w_raise"]))
        L = {"f": 1 - pc, "c": pc - pr, "r": pr}[kind]
        return 0.95 * L + 0.05 / 3
    q = X.percentile(bd) if arm == "A2_made" else X.strength(bd)
    eps = 0.0 if arm == "A4_no_tremble" else P["eps"]
    k = P["k"]
    c = P["rates"].get(X.cell(e["st"], e["frac"], None))
    if c is None:
        return np.ones_like(b)
    p_cont = X.sig(k * (q - X.match_threshold(b, q, k, c["cont"])))
    p_r = X.sig(k * (q - X.match_threshold(b, q, k, c["raise"]))) if c["raise"] > 0.002 else np.zeros_like(b)
    p_r = np.minimum(p_r, p_cont)
    L = {"f": 1 - p_cont, "c": p_cont - p_r, "r": p_r}[kind]
    return (1 - eps) * L + eps / 3


def p_continue(arm, b, bd, st, frac, P):
    """Arm's P(continue | h) against a bet of `frac` x pot (A0/A1 use A3's generic form)."""
    if arm == "A5_fitted":
        return X.sig(design(features(bd), st, frac, False) @ np.array(P["w_cont"]))
    q = X.percentile(bd) if arm == "A2_made" else X.strength(bd)
    c = P["rates"][X.cell(st, frac, None)]
    return X.sig(P["k"] * (q - X.match_threshold(b, q, P["k"], c["cont"])))


# ---------------------------------------------------------------- fit on dev
def response_rows(hands, decs_by_key=None):
    """Every Slumbot response to one of our post-flop bets, with Slumbot's real hand."""
    Xs, yc, yr, bx, by = [], [], [], [], []
    for r in hands:
        bfull = r["board"]
        bds = boards_of(bfull)
        hi = X.hidx(r["bot_hole"])
        for e in events(r["action"], r["me"]):
            if e["st"] > len(bfull) - 2 or len(bfull) < 3:
                continue
            bd = bds[e["st"]]
            if len(bd) < {1: 3, 2: 4, 3: 5}[e["st"]]:
                continue
            if e["frac"] is not None:
                row = design(features(bd)[hi:hi + 1], e["st"], e["frac"], e["xr"])[0]
                Xs.append(row)
                yc.append(float(e["kind"] != "f"))
                yr.append(float(e["kind"] == "r"))
            elif e["st"] == 3 and e["ctx"] == "after_check":
                bx.append(design(features(bd)[hi:hi + 1], 3, 1.0, False)[0])
                by.append(float(e["kind"] == "b"))
    return np.array(Xs), np.array(yc), np.array(yr), np.array(bx), np.array(by)


def fit(out):
    hands, _ = load("dev")
    P = json.load(open("results/external/slumbot/belief_params.json"))
    Xs, yc, yr, bx, by = response_rows(hands)
    w_cont = fit_logit(Xs, yc)
    m = yc == 1
    w_raise = fit_logit(Xs[m], yr[m])
    w_bet = fit_logit(bx, by)
    sizes = [e["bet_frac"] for r in hands for e in events(r["action"], r["me"])
             if e["frac"] is None and e["st"] == 3 and e["ctx"] == "after_check" and e["kind"] == "b"]
    P.update({"w_cont": w_cont.tolist(), "w_raise": w_raise.tolist(), "w_river_bet_after_check": w_bet.tolist(),
              "river_bet_after_check_median_frac": float(np.median(sizes)), "n_response_rows": int(len(yc)),
              "n_river_after_check_rows": int(len(by)), "arms": ARMS,
              "dev_action_logloss": {
                  "cont_model": float(-np.mean(yc * np.log(X.sig(Xs @ w_cont)) + (1 - yc) * np.log(1 - X.sig(Xs @ w_cont)))),
                  "cont_base": float(-np.mean(yc * np.log(yc.mean()) + (1 - yc) * np.log(1 - yc.mean())))}})
    json.dump(P, open(out, "w"), indent=1)
    print({k: v for k, v in P.items() if not k.startswith("w_") and k != "rates"})


# ---------------------------------------------------------------- evaluation
def ci(x):
    x = np.asarray(x, float)
    return [round(float(x.mean()), 4), round(float(1.96 * x.std(ddof=1) / math.sqrt(len(x))), 4) if len(x) > 1 else None]


def x1(hands, decs, P):
    H = {r["key"]: r for r in hands}
    g = defaultdict(lambda: defaultdict(lambda: {"ll": [], "pit": []}))
    for d in decs:
        if d["street"] < 1 or not d["explain"].get("widths"):
            continue
        r = H[d["key"]]
        a = X.hidx(r["bot_hole"])
        called = ("0", "1", "2+")[min(slumbot_calls_before(d), 2)]
        groups = ("all", f"called {called}")
        for arm in ARMS:
            p = belief(arm, d, r["board"], P)
            ll = -math.log(max(p[a], 1e-12))
            pt = X.pit_of(p, d["board"], r["bot_hole"])
            for gname in groups:
                g[gname][arm]["ll"].append(ll)
                g[gname][arm]["pit"].append(pt)
    out = {}
    for gname, arms in g.items():
        base = np.array(arms["A0_scalar"]["ll"])
        a3 = np.array(arms["A3_generic"]["ll"])
        out[gname] = {arm: {"n": len(v["ll"]), "logloss": round(float(np.mean(v["ll"])), 3),
                            "diff_vs_A0": ci(np.array(v["ll"]) - base), "diff_vs_A3": ci(np.array(v["ll"]) - a3),
                            "pit": round(float(np.mean(v["pit"])), 3),
                            "pit_top_quarter": round(float(np.mean(np.array(v["pit"]) > .75)), 3)}
                      for arm, v in arms.items()}
    return out


def action_calibration(hands, P):
    """A5's continue prediction vs the base rate on this part's Slumbot responses (held-out quality of the likelihood)."""
    Xs, yc, _, bx, by = response_rows(hands)
    p = np.clip(X.sig(Xs @ np.array(P["w_cont"])), 1e-6, 1 - 1e-6)
    base = np.mean([v["cont"] for v in P["rates"].values() if "cont" in v])
    # base rate per cell is the fair comparison: rebuild from the fitted dev rates by size bucket and street
    st = np.where(Xs[:, 15] == 1, 3, np.where(Xs[:, 14] == 1, 2, 1))
    frac = Xs[:, 13]
    pb = np.array([P["rates"].get(X.cell(int(s), float(f), None), {"cont": base})["cont"] for s, f in zip(st, frac)])
    pb = np.clip(pb, 1e-6, 1 - 1e-6)
    ll = lambda q: float(-np.mean(yc * np.log(q) + (1 - yc) * np.log(1 - q)))
    bins = np.digitize(p, [0.2, 0.4, 0.6, 0.8])
    rel = [{"bin": int(b), "n": int((bins == b).sum()), "pred": round(float(p[bins == b].mean()), 3),
            "actual": round(float(yc[bins == b].mean()), 3)} for b in range(5) if (bins == b).any()]
    pbet = np.clip(X.sig(bx @ np.array(P["w_river_bet_after_check"])), 1e-6, 1 - 1e-6)
    return {"n": int(len(yc)), "logloss_A5": round(ll(p), 4), "logloss_cell_rate": round(ll(pb), 4),
            "reliability_A5": rel,
            "river_bet_after_check": {"n": int(len(by)), "logloss_model": round(float(-np.mean(by * np.log(pbet) + (1 - by) * np.log(1 - pbet))), 4),
                                      "logloss_rate": round(float(-np.mean(by * np.log(by.mean()) + (1 - by) * np.log(1 - by.mean())) if len(by) else 0), 4)}}


def x2(hands, decs, P):
    H = {r["key"]: r for r in hands}
    n_hands = len(hands)
    out = {}
    for arm in ("A3_generic", "A5_fitted"):
        rows = []
        for d in decs:
            if d["street"] != 3 or d["to_call"] != 0 or d["action"][0] != "b" or d["explain"].get("why") != "value bet":
                continue
            r = H[d["key"]]
            board = r["board"][:5]
            b = belief(arm, d, r["board"], P)
            Bt = int(d["action"][1:]) - d["my_bet"]
            Pt = d["pot"]
            s = X.scores(board)
            mine = s[X.hidx(d["hole"])]
            win = np.where(s > mine, 1.0, np.where(s == mine, 0.5, 0.0))
            pc = p_continue(arm, b, board, 3, Bt / Pt, P)
            wc = b * pc
            eq_cont = float((wc * win).sum() / max(wc.sum(), 1e-12))
            ev_bet = (1 - wc.sum()) * Pt + float((wc * (win * (Pt + 2 * Bt) - Bt)).sum())
            bb = d["me"] == 0
            ai = X.hidx(r["bot_hole"])
            w_real = float(win[ai])
            if bb:
                S = P["river_bet_after_check_median_frac"] * Pt
                pbet = X.sig(design(features(board), 3, 1.0, False) @ np.array(P["w_river_bet_after_check"]))
                wb = b * pbet
                eq_vs_bet = float((wb * win).sum() / max(wb.sum(), 1e-12))
                call = eq_vs_bet >= S / (Pt + 2 * S)
                after_bet = (win * (Pt + 2 * S) - S) if call else np.zeros_like(win)
                ev_check = float((b * ((1 - pbet) * win * Pt + pbet * after_bet)).sum())
                pb_real = float(pbet[ai])
                real_after = (w_real * (Pt + 2 * S) - S) if call else 0.0
                cf_real = (1 - pb_real) * w_real * Pt + pb_real * real_after - Pt / 2
            else:
                ev_check = float((b * win).sum()) * Pt
                cf_real = w_real * Pt - Pt / 2
            cont = slumbot_reply(d, r["action"]) in ("c", "b")
            rows.append({"pos": "BB" if bb else "BTN", "stated": d["explain"]["eq"], "eq_cont": eq_cont,
                         "actual_eq": exact_eq(d["hole"], r["bot_hole"], board) if cont else None,
                         "flip": ev_bet <= ev_check, "model_gain": ev_check - ev_bet,
                         "cf_gain": cf_real - r["winnings"], "real_gain": (w_real * Pt - Pt / 2) - r["winnings"]})
        o = {}
        for pos in ("BB", "BTN", "all"):
            rs = [x for x in rows if pos == "all" or x["pos"] == pos]
            cr = [x for x in rs if x["actual_eq"] is not None]
            fl = [x for x in rs if x["flip"]]

            def per100(key):
                v = np.zeros(n_hands)
                v[:len(fl)] = [x[key] / X.BB for x in fl]
                return [round(float(v.sum() / n_hands * 100), 2), round(float(1.96 * v.std(ddof=1) * 100 / math.sqrt(n_hands)), 2)]
            o[pos] = {"bets": len(rs), "continued": len(cr),
                      "i_immediate": {"stated": round(float(np.mean([x["stated"] for x in cr])), 3),
                                      "predicted": round(float(np.mean([x["eq_cont"] for x in cr])), 3),
                                      "actual": round(float(np.mean([x["actual_eq"] for x in cr])), 3)},
                      "flipped_to_check": len(fl),
                      "ii_one_street_counterfactual_bb_per_100": per100("cf_gain"),
                      "ii_model_expected_bb_per_100": round(float(sum(x["model_gain"] for x in fl) / X.BB / n_hands * 100), 2),
                      "iii_realised_checkdown_bb_per_100": per100("real_gain")}
        out[arm] = o
    return out


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fit")
    f.add_argument("--out", required=True)
    e = sub.add_parser("eval")
    e.add_argument("--part", required=True)
    e.add_argument("--params", required=True)
    e.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.cmd == "fit":
        fit(a.out)
        return
    P = json.load(open(a.params))
    hands, decs = load(a.part)
    res = {"part": a.part, "X1": x1(hands, decs, P), "action_calibration": action_calibration(hands, P),
           "X2": x2(hands, decs, P)}
    json.dump(res, open(a.out, "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
