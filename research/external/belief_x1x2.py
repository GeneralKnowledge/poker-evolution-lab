"""X1 + X2: hand-level beliefs about Slumbot vs L1.1's width + keep range (read-only; L1.1 unchanged).

Study "Learn from strong poker bots' source code" (2026-12-24). Slumbot2019 (`vcfr.cpp` OppChoice) and Sharingan
(`beliefs.rs`) keep one weight per hole pair and multiply it by P(action | hand). L1.1 keeps a preflop width and one
`keep` scalar (x0.75 per call, halved by narrow 0.5), measured against random hands on the board. This script asks,
on the saved Slumbot replay of PR 29 (Slumbot's cards are revealed on every hand, folds included, so there is no
showdown selection):

X1  Does a hand-level belief with a generic action likelihood place Slumbot's real hand better than L1.1's range?
    Belief: prior = L1.1's own preflop width (same for both arms), then for every Slumbot post-flop action a
    likelihood that is monotone in the hand's made-hand percentile on that street's board,
        P(continue | h) = sigmoid(k (q_h - t)),
    t set so the belief-weighted mean equals Slumbot's observed frequency for that cell (street x bet-size bucket,
    or street x first/after-check for its own bets); raise = same form with its own rate; tremble eps:
    lik' = (1 - eps) lik + eps / n_actions. Frequencies are opponent statistics L1.1 could collect online.
    Metrics at every L1.1 post-flop decision: PIT (share of belief hands weaker than Slumbot's, 0.5 = calibrated) and
    log loss of Slumbot's real hand. Both arms get the same floor (5% uniform) so log loss is finite.

X2  L1.1's river value bets (checked to or first to act, why == "value bet") re-tested against the belief: bet only if
        EV_bet = P(fold) * pot + sum_cont b(h) P(cont|h) [win_h (pot + 2B) - B]  >  EV_check = eq_all * pot
    (primary rule, fixed before the held-out run; check value = check-down). Secondary: eq vs continuing hands >= 0.5.
    Realised effect of each bet the rule would check: check-down winnings with the real cards minus the real result
    of the hand. Exact when L1.1 is the button (its check ends the river); for the big blind (first to act) it
    assumes Slumbot checks behind, so the BB figure is approximate.

Protocol: parameters (k, eps, frequencies) are fitted on dev (seed 423 hands 0-9999) and frozen to
results/external/slumbot/belief_params.json; the held-out part (seed 423 hands 10000-19999 + seed 420) is then run
with the frozen file. Pass (from the study doc): X1 = held-out PIT after 2+ calls moves from ~0.67 toward 0.5 and
log loss beats L1.1's range; X2 = held-out realised gain bound > 0, BB and BTN reported separately.

    python -m research.external.belief_x1x2 fit --out results/external/slumbot/belief_params.json
    python -m research.external.belief_x1x2 eval --part holdout --params results/external/slumbot/belief_params.json \
        --out results/external/slumbot/belief_holdout.json
"""
from __future__ import annotations

import argparse
import json
import math
import zlib
from collections import defaultdict

import numpy as np

from poker.strategy.cards import DECK
from poker.strategy.fasteval import ID, ev
from poker.strategy.ranges import combos_by_strength

from .river_diag import load, slumbot_calls_before

BB = 100
FLOOR = 0.05          # uniform mixture in both arms' priors
HOLES = [(DECK[a], DECK[b]) for a in range(52) for b in range(a + 1, 52)]
HIDX = {h: i for i, h in enumerate(HOLES)}
HID = np.array([[ID[a], ID[b]] for a, b in HOLES])
CARDMASK = {c: np.array([c in h for h in HOLES]) for c in DECK}
ORDER = np.array([HIDX[tuple(sorted(h, key=DECK.index))] for h in combos_by_strength()])  # strongest first
SIZE_EDGES = (0.4, 0.8, 1.2)


def hidx(h):
    return HIDX[tuple(sorted(h, key=DECK.index))]


def dead_mask(cards):
    m = np.zeros(len(HOLES), bool)
    for c in cards:
        m |= CARDMASK[c]
    return m


_score_cache: dict = {}


def scores(board):
    """phevaluator score of every hole pair on this board (lower = stronger); colliding pairs get a huge score."""
    key = tuple(board)
    if key not in _score_cache:
        b = [ID[c] for c in board]
        s = np.array([ev(b + [int(x), int(y)]) for x, y in HID], dtype=np.int64)
        s[dead_mask(board)] = 1 << 30
        if len(_score_cache) > 50000:
            _score_cache.clear()
        _score_cache[key] = s
    return _score_cache[key]


def percentile(board):
    """Made-hand percentile q in [0, 1] (1 = strongest) among hole pairs live on this board."""
    s = scores(board)
    live = s < (1 << 30)
    srt = np.sort(s[live])
    worse = len(srt) - np.searchsorted(srt, s, side="right")
    ties = np.searchsorted(srt, s, side="right") - np.searchsorted(srt, s, side="left")
    q = (worse + 0.5 * (ties - 1)) / max(1, len(srt) - 1)
    q[~live] = 0.0
    return q


_pa_cache: dict = {}


def strength(board):
    """Potential-aware strength in [0, 1]: the hand's made-hand percentile on the completed board, averaged over
    run-outs (all rivers on the turn; 40 seeded turn+river pairs on the flop; the made-hand percentile on the river).
    The likelihood feature: v1 used the made-hand percentile on the current board and failed on dev (see doc)."""
    if len(board) == 5:
        return percentile(board)
    key = tuple(board)
    if key in _pa_cache:
        return _pa_cache[key]
    rest = [c for c in DECK if c not in board]
    if len(board) == 4:
        runs = [[c] for c in rest]
    else:
        rng = np.random.default_rng(zlib.crc32("".join(key).encode()))
        runs = [list(rng.choice(rest, 2, replace=False)) for _ in range(40)]
    tot = np.zeros(len(HOLES))
    cnt = np.zeros(len(HOLES))
    for run in runs:
        q = percentile(list(board) + run)
        live = ~dead_mask(list(board) + run)
        tot[live] += q[live]
        cnt[live] += 1
    out = np.where(cnt > 0, tot / np.maximum(cnt, 1), 0.0)
    if len(_pa_cache) > 20000:
        _pa_cache.clear()
    _pa_cache[key] = out
    return out


def prior(width, dead):
    k = max(10, min(len(ORDER), int(width * len(ORDER))))
    p = np.zeros(len(HOLES))
    p[ORDER[:k]] = 1.0
    p[dead] = 0
    if p.sum() == 0:
        p[~dead] = 1.0
    p /= p.sum()
    u = (~dead).astype(float)
    u /= u.sum()
    return (1 - FLOOR) * p + FLOOR * u


def l11_range(width, keep, board, dead):
    """Density of L1.1's assumed range: top-width combos, rejection to the top `keep` of live hands by made-hand score
    (exact quantile instead of 120 random hands), with its 30-try fallback; plus the same uniform floor."""
    k = max(10, min(len(ORDER), int(width * len(ORDER))))
    top = np.zeros(len(HOLES), bool)
    top[ORDER[:k]] = True
    top &= ~dead
    if not top.any():
        top = ~dead
    if keep < 0.999 and len(board) >= 3:
        s = scores(board).copy()
        s[dead] = 1 << 30
        srt = np.sort(s[~dead])
        th = srt[min(len(srt) - 1, max(0, int(keep * len(srt)) - 1))]
        ok = top & (s <= th)
        a = ok.sum() / top.sum()
        fail = (1 - a) ** 30
        p = np.zeros(len(HOLES))
        if ok.any():
            p[ok] += (1 - fail) / ok.sum()
        p[top] += fail / top.sum() if ok.any() else 1.0 / top.sum()
    else:
        p = top / top.sum()
    u = (~dead).astype(float)
    u /= u.sum()
    return (1 - FLOOR) * p + FLOOR * u


def sig(x):
    return 1.0 / (1.0 + np.exp(-x))


def match_threshold(b, q, k, rate):
    """t such that sum b * sigmoid(k (q - t)) = rate (bisection; b sums to 1)."""
    rate = min(max(rate, 1e-3), 1 - 1e-3)
    lo, hi = -2.0, 3.0
    for _ in range(40):
        t = (lo + hi) / 2
        if (b * sig(k * (q - t))).sum() > rate:
            lo = t
        else:
            hi = t
    return (lo + hi) / 2


def size_bucket(frac):
    return sum(frac >= e for e in SIZE_EDGES)


def street_events(action, me):
    """Post-flop Slumbot actions with context: (street, token, facing_frac or None, first_or_after_check)."""
    streets = action.split("/")
    pot = 0
    out = []
    for st, s in enumerate(streets):
        toks, i = [], 0
        while i < len(s):
            j = i + 1
            if s[i] == "b":
                while j < len(s) and s[j].isdigit():
                    j += 1
            toks.append(s[i:j])
            i = j
        if st == 0:
            contrib = {1: 50, 0: 100}
        else:
            contrib = {0: 0, 1: 0}
        first = 1 if st == 0 else 0   # pre-flop the button (seat 1, small blind) acts first
        for t, tok in enumerate(toks):
            seat = first if t % 2 == 0 else 1 - first
            other = 1 - seat
            facing = contrib[other] - contrib[seat]
            if st >= 1 and seat != me:
                if facing > 0:
                    out.append((st, tok, facing / max(1, pot + contrib[seat] + contrib[other] - facing), None))
                else:
                    out.append((st, tok, None, "first" if t == 0 else "after_check"))
            if tok == "c":
                contrib[seat] = contrib[other]
            elif tok[0] == "b":
                contrib[seat] = int(tok[1:])
        pot += contrib[0] + contrib[1]
    return out


def action_kind(tok, facing):
    if facing is not None:
        return "f" if tok == "f" else ("r" if tok[0] == "b" else "c")
    return "b" if tok[0] == "b" else "k"


def cell(st, facing, ctx):
    return f"{st}:face{size_bucket(facing)}" if facing is not None else f"{st}:{ctx}"


def likelihood(b, q, k, eps, rates, st, tok, facing, ctx):
    c = rates.get(cell(st, facing, ctx))
    kind = action_kind(tok, facing)
    if c is None:
        return np.ones_like(b)
    if facing is not None:
        cont, rr = c["cont"], c["raise"]
        p_cont = sig(k * (q - match_threshold(b, q, k, cont)))
        p_r = sig(k * (q - match_threshold(b, q, k, rr))) if rr > 0.002 else np.zeros_like(b)
        p_r = np.minimum(p_r, p_cont)
        lik = {"f": 1 - p_cont, "c": p_cont - p_r, "r": p_r}[kind]
        n = 3
    else:
        p_b = sig(k * (q - match_threshold(b, q, k, c["bet"])))
        lik = p_b if kind == "b" else 1 - p_b
        n = 2
    return (1 - eps) * lik + eps / n


def belief_at(d, board_full, k, eps, rates, cond="all"):
    dead = dead_mask(d["hole"] + d["board"])
    w = d["explain"]["widths"][0]
    b = prior(w, dead)
    for st, tok, facing, ctx in street_events(d["prefix"], d["me"]):
        if cond == "facing" and facing is None:
            continue   # v3: condition only on Slumbot's responses to bets (the information L1.1's keep uses)
        bd = board_full[:{1: 3, 2: 4, 3: 5}[st]]
        q = strength(bd)
        b = b * likelihood(b, q, k, eps, rates, st, tok, facing, ctx)
        b[dead] = 0
        b /= b.sum()
    return b


def pit_of(p, board, actual):
    s = scores(board)
    a = s[hidx(actual)]
    return float(p[s > a].sum() + 0.5 * p[s == a].sum())


def fit_rates(hands):
    cnt = defaultdict(lambda: defaultdict(int))
    for r in hands:
        for st, tok, facing, ctx in street_events(r["action"], r["me"]):
            cnt[cell(st, facing, ctx)][action_kind(tok, facing)] += 1
    rates = {}
    for c, d in cnt.items():
        n = sum(d.values())
        if "face" in c:
            rates[c] = {"n": n, "cont": (d["c"] + d["r"]) / n, "raise": d["r"] / n}
        else:
            rates[c] = {"n": n, "bet": d["b"] / n}
    return rates


def postflop_decs(decs):
    return [d for d in decs if d["street"] >= 1 and d["explain"].get("widths")]


def x1(hands, decs, k, eps, rates, sample=None, cond="all"):
    H = {r["key"]: r for r in hands}
    g = defaultdict(lambda: {"n": 0, "pit_l11": [], "pit_bel": [], "ll_l11": [], "ll_bel": []})
    ds = postflop_decs(decs)
    if sample:
        ds = ds[::sample]
    for d in ds:
        r = H[d["key"]]
        dead = dead_mask(d["hole"] + d["board"])
        ex = d["explain"]
        p0 = l11_range(ex["widths"][0], (ex.get("keeps") or [1.0])[0], d["board"], dead)
        p1 = belief_at(d, r["board"], k, eps, rates, cond)
        a = hidx(r["bot_hole"])
        called = slumbot_calls_before(d)
        st = ("flop", "turn", "river")[d["street"] - 1]
        for key in ("all", st, f"{st}: called {('0', '1', '2+')[min(called, 2)]}",
                    f"called {('0', '1', '2+')[min(called, 2)]}"):
            x = g[key]
            x["n"] += 1
            x["pit_l11"].append(pit_of(p0, d["board"], r["bot_hole"]))
            x["pit_bel"].append(pit_of(p1, d["board"], r["bot_hole"]))
            x["ll_l11"].append(-math.log(max(p0[a], 1e-12)))
            x["ll_bel"].append(-math.log(max(p1[a], 1e-12)))
    out = {}
    for key, x in sorted(g.items()):
        dl = np.array(x["ll_bel"]) - np.array(x["ll_l11"])
        out[key] = {"n": x["n"],
                    "pit_l11": round(float(np.mean(x["pit_l11"])), 3),
                    "pit_belief": round(float(np.mean(x["pit_bel"])), 3),
                    "top_quarter_l11": round(float(np.mean(np.array(x["pit_l11"]) > .75)), 3),
                    "top_quarter_belief": round(float(np.mean(np.array(x["pit_bel"]) > .75)), 3),
                    "logloss_l11": round(float(np.mean(x["ll_l11"])), 3),
                    "logloss_belief": round(float(np.mean(x["ll_bel"])), 3),
                    "logloss_diff_ci95": [round(float(dl.mean()), 3),
                                          round(float(1.96 * dl.std(ddof=1) / math.sqrt(len(dl))), 3) if len(dl) > 1
                                          else None]}
    return out


def x2(hands, decs, k, eps, rates, cond="all"):
    H = {r["key"]: r for r in hands}
    n_hands = len(hands)
    rows = []
    for d in decs:
        if d["street"] != 3 or d["to_call"] != 0 or d["action"][0] != "b" or d["explain"].get("why") != "value bet":
            continue
        r = H[d["key"]]
        board = r["board"][:5]
        b = belief_at(d, r["board"], k, eps, rates, cond)
        q = percentile(board)
        B = int(d["action"][1:]) - d["my_bet"]
        P = d["pot"]
        c = rates.get(f"3:face{size_bucket(B / P)}")
        p_cont = sig(k * (q - match_threshold(b, q, k, c["cont"])))
        s = scores(board)
        mine = s[hidx(d["hole"])]
        win = np.where(s > mine, 1.0, np.where(s == mine, 0.5, 0.0))
        eq_all = float((b * win).sum())
        wc = b * p_cont
        f = 1 - wc.sum()
        eq_cont = float((wc * win).sum() / max(wc.sum(), 1e-12))
        ev_bet = f * P + float((wc * (win * (P + 2 * B) - B)).sum())
        ev_check = eq_all * P
        actual = s[hidx(r["bot_hole"])]
        w_real = 1.0 if actual > mine else 0.5 if actual == mine else 0.0
        delta = (w_real * P - P / 2) - r["winnings"]   # check-down minus what actually happened
        rows.append({"pos": "BB" if d["me"] == 0 else "BTN", "stated": d["explain"]["eq"], "eq_all": eq_all,
                     "eq_cont": eq_cont, "ev_bet": ev_bet, "ev_check": ev_check,
                     "flip_ev": ev_bet <= ev_check, "flip_half": eq_cont < 0.5, "delta": delta,
                     "large": abs(r["winnings"]) >= 5000, "size": B / P})
    out = {"river_value_bets": len(rows), "hands": n_hands}
    for pos in ("BB", "BTN", "all"):
        rs = [x for x in rows if pos == "all" or x["pos"] == pos]
        if not rs:
            continue
        o = {"n": len(rs), "mean_stated_eq": round(np.mean([x["stated"] for x in rs]), 3),
             "mean_belief_eq_all": round(np.mean([x["eq_all"] for x in rs]), 3),
             "mean_belief_eq_vs_continuing": round(np.mean([x["eq_cont"] for x in rs]), 3)}
        for rule in ("flip_ev", "flip_half"):
            fl = [x for x in rs if x[rule]]
            per_hand = np.zeros(n_hands)
            per_hand[:len(fl)] = [x["delta"] / BB for x in fl]
            sd = per_hand.std(ddof=1) * 100 / math.sqrt(n_hands) * 1.96
            o[rule] = {"bets_checked_instead": len(fl), "share": round(len(fl) / len(rs), 3),
                       "of_which_large_pots": sum(x["large"] for x in fl),
                       "realised_gain_bb_per_100": [round(float(per_hand.sum() / n_hands * 100), 2), round(float(sd), 2)],
                       "kept_bets_realised_bb_per_100": round(float(sum(-x["delta"] for x in rs if not x[rule])
                                                                    / BB / n_hands * 100), 2)}
        out[pos] = o
    return out


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fit")
    f.add_argument("--out", required=True)
    f.add_argument("--sample", type=int, default=3, help="every n-th dev decision for the k grid")
    e = sub.add_parser("eval")
    e.add_argument("--part", required=True)
    e.add_argument("--params", required=True)
    e.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.cmd == "fit":
        hands, decs = load("dev")
        rates = fit_rates(hands)
        eps = 0.05
        grid = {}
        for cond in ("all", "facing"):
            for k in (2.0, 4.0, 8.0, 16.0):
                res = x1(hands, decs, k, eps, rates, sample=a.sample, cond=cond)
                grid[f"{cond}:{k}"] = res["all"]["logloss_belief"]
                print(cond, k, res["all"], res.get("called 2+"))
        best = min(grid, key=grid.get)
        cond, k = best.split(":")[0], float(best.split(":")[1])
        json.dump({"k": k, "cond": cond, "eps": eps, "floor": FLOOR, "rates": rates, "k_grid_dev_logloss": grid,
                   "fitted_on": "dev (seed 423 hands 0-9999)"}, open(a.out, "w"), indent=1)
        print("chosen k", k)
    else:
        p = json.load(open(a.params))
        hands, decs = load(a.part)
        res = {"part": a.part, "params": a.params, "k": p["k"], "eps": p["eps"],
               "cond": p.get("cond", "all"),
               "X1": x1(hands, decs, p["k"], p["eps"], p["rates"], cond=p.get("cond", "all")),
               "X2": x2(hands, decs, p["k"], p["eps"], p["rates"], cond=p.get("cond", "all"))}
        json.dump(res, open(a.out, "w"), indent=1)
        print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
