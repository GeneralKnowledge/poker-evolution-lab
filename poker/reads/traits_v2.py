"""Trait observer v2 (milestone 3): posterior trait strengths from public play, accumulated over sessions.

Audit (experiments/trait_audit.md): one SNG holds 1-3 deviations for most traits, showdown-only signals halve
what is seen, two v1 proxies measured other traits, and z-flags against the whole population read style as
trait. v2 therefore:

- counts PUBLIC events in context cells (event type x state window x observed style band). State windows
  (after a loss >= 25 bb within 30 hands, after a win >= 20 bb within 20 hands) are public: they come from
  visible payoffs. Showdown cards enter only as composition events among shown hands (e.g. "of the shown hands
  that called a pre-flop raise, how many were non-premium aces"); their rates are FITTED on shown hands of the
  training population, so the showdown selection is inside the fitted rates rather than ignored.
- models each cell's rate as linear in trait strengths, p = b + sum_t d_t s_t, with b and d fitted by weighted
  least squares on training players whose strengths are known (scoring truth, never the observer's input).
  Only traits whose mechanism can move an event get a d (MECHANISM below), so the read cannot borrow a
  spurious correlation from an unrelated trait.
- reads each player with a mean-field posterior over a strength grid per trait (prior = training prevalence),
  so overlapping traits that move the same events share the explanation instead of each claiming it.

Nothing here sees hidden cards. `Collector.update(res)` takes the public hand result only.
"""
from __future__ import annotations

import math
from collections import defaultdict

from ..strategy.cards import hand_class
from .regime import made_class

TRAITS = ("ace_attachment", "fit_or_fold", "concealment", "sunk_cost", "chase", "good_fold", "tilt", "fear",
          "overconfidence")
PREMIUM = {"AA", "KK", "QQ", "AKs", "AKo"}
GRID = tuple(i / 10 for i in range(10))
EVENTS = ("pf_face_raise", "pf_open", "flop_face", "late_face", "late_big", "post_open", "face_raise",
          "sd_ace", "sd_conceal", "sd_weakcall", "sd_drawcall")
MECHANISM = {
    "pf_face_raise": ("ace_attachment", "fear", "overconfidence"),
    "pf_open": ("fear", "overconfidence", "tilt"),
    "flop_face": ("fit_or_fold", "chase", "sunk_cost", "fear", "overconfidence"),
    "late_face": ("chase", "sunk_cost", "fear", "overconfidence"),
    "late_big": ("good_fold", "chase", "sunk_cost", "fear", "overconfidence"),
    "post_open": ("concealment", "overconfidence"),
    "face_raise": ("tilt",),
    "sd_ace": ("ace_attachment",),
    "sd_conceal": ("concealment",),
    "sd_weakcall": ("sunk_cost", "overconfidence", "chase"),
    "sd_drawcall": ("chase",),
}
LOSS_BB, LOSS_HANDS, WIN_BB, WIN_HANDS = 25, 30, 20, 20


def has_draw(hole, board) -> bool:
    from ..agents.archetypes import has_draw as hd
    return hd(hole, board)


def _board_at(board, street):
    return board[: (0 if street == 0 else 2 + street)]


def band(vpip: float) -> str:
    return "tight" if vpip < 0.2 else "mid" if vpip < 0.32 else "loose"


class Collector:
    """Per player: counts[(event, window)] = [hits, n], plus vpip for the style band. Public data only."""

    def __init__(self):
        self.counts: dict = defaultdict(lambda: defaultdict(lambda: [0, 0]))
        self.vpip: dict = defaultdict(lambda: [0, 0])
        self.timer: dict = defaultdict(lambda: {"L": 0, "W": 0})

    def _add(self, name, ev, win, hit):
        c = self.counts[name][(ev, win)]
        c[0] += bool(hit)
        c[1] += 1

    def update(self, res) -> None:
        for seat, name in enumerate(res.players):
            t = self.timer[name]
            win = "L" if t["L"] else "W" if t["W"] else "N"
            ev = [(i, e) for i, e in enumerate(res.history) if e.seat == seat]
            if not ev:
                pass
            raised_before = set()
            seen_raise = False
            for i, e in enumerate(res.history):
                if e.street == 0:
                    if e.seat == seat:
                        raised_before.add(i) if seen_raise else None
                    if e.kind == "r":
                        seen_raise = True
            vp = False
            for i, e in ev:
                facing = e.to_call > 0
                if e.street == 0:
                    if facing and i in raised_before:
                        self._add(name, "pf_face_raise", win, e.kind != "f")
                    elif i not in raised_before:
                        self._add(name, "pf_open", win, e.kind == "r" or (e.kind == "c" and facing))
                    vp |= e.kind == "r" or (e.kind == "c" and facing)
                else:
                    if facing:
                        if e.street == 1:
                            self._add(name, "flop_face", win, e.kind == "f")
                        elif e.to_call >= 0.9 * max(1, e.pot_before):
                            self._add(name, "late_big", win, e.kind == "f")
                        else:
                            self._add(name, "late_face", win, e.kind == "f")
                    else:
                        self._add(name, "post_open", win, e.kind == "c")
                if facing:
                    self._add(name, "face_raise", win, e.kind == "r")
            if any(e.street == 0 for _, e in ev):
                self.vpip[name][0] += vp
                self.vpip[name][1] += 1
            shown = res.shown[seat] if seat < len(res.shown) else None
            if shown:
                if any(e.street == 0 and e.kind == "c" and i in raised_before for i, e in ev):
                    self._add(name, "sd_ace", win, "A" in (shown[0][0], shown[1][0])
                              and hand_class(list(shown)) not in PREMIUM)
                strong_open = [e for _, e in ev if e.street > 0 and e.to_call == 0
                               and made_class(shown, _board_at(res.board, e.street)) == "strong"]
                if strong_open:
                    self._add(name, "sd_conceal", win, any(e.kind == "c" for e in strong_open))
                late_calls = [e for _, e in ev if e.street >= 2 and e.kind == "c" and e.to_call > 0]
                if late_calls:
                    self._add(name, "sd_weakcall", win, any(made_class(shown, _board_at(res.board, e.street))
                                                            == "weak" for e in late_calls))
                draw_calls = [e for _, e in ev if e.street in (1, 2) and e.kind == "c" and e.to_call > 0]
                if draw_calls:
                    self._add(name, "sd_drawcall", win, any(has_draw(shown, _board_at(res.board, e.street))
                                                            for e in draw_calls))
            won = res.payoffs[seat] / max(1, res.bb)
            t["L"], t["W"] = max(0, t["L"] - 1), max(0, t["W"] - 1)
            if won <= -LOSS_BB:
                t["L"] = LOSS_HANDS
            if won >= WIN_BB:
                t["W"] = WIN_HANDS

    def snapshot(self, name) -> dict:
        """Plain counts for one player: {'cells': {'ev|win': [h, n]}, 'vpip': [h, n]}."""
        return {"cells": {f"{k[0]}|{k[1]}": list(v) for k, v in self.counts[name].items()},
                "vpip": list(self.vpip[name])}


def merge(a: dict, b: dict) -> dict:
    out = {"cells": {k: list(v) for k, v in a["cells"].items()}, "vpip": [a["vpip"][0] + b["vpip"][0],
                                                                         a["vpip"][1] + b["vpip"][1]]}
    for k, v in b["cells"].items():
        c = out["cells"].setdefault(k, [0, 0])
        c[0] += v[0]
        c[1] += v[1]
    return out


def player_band(snap) -> str:
    h, n = snap["vpip"]
    return band((h + 1) / (n + 4))


def fit(players: list[dict], ridge: float = 1.0, min_n: int = 1) -> dict:
    """players: [{'snap': ..., 'strength': {trait: s}}]. Returns tables {'ev|win|band': {'b': .., 'd': {t: ..}}}."""
    import numpy as np
    rows = defaultdict(list)
    for p in players:
        bd = player_band(p["snap"])
        for k, (h, n) in p["snap"]["cells"].items():
            if n >= min_n:
                rows[f"{k}|{bd}"].append((h, n, p["strength"]))
                rows[f"{k}|all"].append((h, n, p["strength"]))
    tables = {}
    for key, rs in rows.items():
        ev = key.split("|")[0]
        ts = MECHANISM[ev]
        X = np.array([[1.0] + [r[2].get(t, 0.0) for t in ts] for r in rs])
        y = np.array([r[0] / r[1] for r in rs])
        w = np.array([r[1] for r in rs], dtype=float)
        A = X.T @ (X * w[:, None]) + ridge * np.diag([0.0] + [1.0] * len(ts))
        coef = np.linalg.solve(A + 1e-9 * np.eye(len(ts) + 1), X.T @ (w * y))
        tables[key] = {"b": float(coef[0]), "d": {t: float(c) for t, c in zip(ts, coef[1:])},
                       "n": float(w.sum()), "players": len(rs)}
    return tables


def _loglik(h, n, p):
    p = min(0.995, max(0.005, p))
    return h * math.log(p) + (n - h) * math.log(1 - p)


def posterior(snap: dict, tables: dict, prior0: float = 2 / 3, iters: int = 4, min_cell_players: int = 20,
              temper: float = 1.0) -> dict:
    """Mean-field posterior over GRID per trait. Returns {trait: [p(s) for s in GRID]}."""
    bd = player_band(snap)
    cells = []
    for k, (h, n) in snap["cells"].items():
        tb = tables.get(f"{k}|{bd}")
        if tb is None or tb["players"] < min_cell_players:
            tb = tables.get(f"{k}|all")
        if tb is None:
            continue
        cells.append((h, n, tb))
    prior = [prior0] + [0.0] * (len(GRID) - 1)
    rest = [s for s in GRID if 0.15 < s < 0.85]
    for i, s in enumerate(GRID):
        if s in rest:
            prior[i] = (1 - prior0) / len(rest)
    post = {t: list(prior) for t in TRAITS}
    mean = {t: sum(p * s for p, s in zip(post[t], GRID)) for t in TRAITS}
    for _ in range(iters):
        for t in TRAITS:
            lp = []
            for i, s in enumerate(GRID):
                if prior[i] <= 0:
                    lp.append(-1e18)
                    continue
                ll = math.log(prior[i])
                for h, n, tb in cells:
                    if t not in tb["d"]:
                        continue
                    p = tb["b"] + sum(dv * (s if u == t else mean[u]) for u, dv in tb["d"].items())
                    ll += temper * _loglik(h, n, p)
                lp.append(ll)
            m = max(lp)
            z = [math.exp(x - m) for x in lp]
            tot = sum(z)
            post[t] = [x / tot for x in z]
            mean[t] = sum(p * s for p, s in zip(post[t], GRID))
    return post


def p_present(dist, thr: float = 0.3) -> float:
    return sum(p for p, s in zip(dist, GRID) if s >= thr - 1e-9)
