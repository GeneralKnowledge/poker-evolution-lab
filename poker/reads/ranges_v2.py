"""Weighted-range v2 (milestone 2, user go 22 Dec 11:49): data-fitted action likelihoods with uncertainty.

The audit (experiments/weighted_range_audit.md) found the v1 range fails to transfer because its hand-written
likelihoods are overconfident and its post-flop policy assumes a bet means a made hand. v2 replaces the
hand-written policy with likelihoods MEASURED from a training population (the opponents' real actions and real
cards, from simulator histories used only for fitting), smoothed hierarchically so sparse situations fall back to
coarser ones, and tempered by a fitted exponent. Arms (all public information only at play time):

  P  position-conditioned: pre-flop likelihood by strength, position, facing a bet, raises, depth; no post-flop
     updates
  S  style-conditioned: P, keyed also by the player's counted VPIP band once enough hands are seen
  A  action-conditioned: S plus post-flop likelihood by made-hand strength, draw, street, facing a bet, raises,
     pot odds (so bluffs, semi-bluffs and slow-plays carry the mass the training data gave them)
  K  combined with uncertainty: A mixed with P (weight lambda), a robust fallback

Every belief keeps an EPS floor. The fitted tables are a JSON artifact with its own provenance (seeds, fields,
code hash); `load(path)` reads it.
"""
from __future__ import annotations

import json
import math
from collections import defaultdict

from .ranges import EPS, board_strength, combos

ACTS = ("f", "c", "r")
SUITS = "cdhs"
RANKS = "23456789TJQKA"
PSEUDO = 20.0  # pseudo-count tying a cell to its coarser parent
MIN_STYLE_HANDS = 15
VPIP_BANDS = (0.2, 0.35)  # tight < 0.2 <= medium < 0.35 <= loose


def draw_kind(hole, board) -> int:
    """0 none, 1 open-ended straight draw, 2 flush draw, 3 both (flop and turn; a hole card must be used)."""
    if len(board) not in (3, 4):
        return 0
    cards = list(hole) + list(board)
    fd = any(sum(c[1] == s for c in cards) == 4 and any(h[1] == s for h in hole) for s in SUITS)
    vals = {RANKS.index(c[0]) for c in cards}
    if 12 in vals:
        vals.add(-1)
    hv = {RANKS.index(h[0]) for h in hole} | ({-1} if any(h[0] == "A" for h in hole) else set())
    oe = False
    for lo in range(0, 9):
        run = set(range(lo, lo + 4))
        if run <= vals and run & hv and lo - 1 not in vals and lo + 4 not in vals:
            oe = True
    return (1 if oe else 0) + (2 if fd else 0)


def vpip_band(v: float | None) -> int:
    if v is None:
        return -1
    return 0 if v < VPIP_BANDS[0] else 1 if v < VPIP_BANDS[1] else 2


def context(street, to_call, raises, pos, depth_bb, pot_before) -> tuple:
    """Public situation of one action (the same at fitting and at play time)."""
    facing = 1 if to_call > 0 else 0
    rb = min(raises, 2)
    if street == 0:
        pb = 0 if pos < 0.34 else 1 if pos < 0.67 else 2
        db = 0 if depth_bb < 12 else 1 if depth_bb < 30 else 2
        return (0, facing, rb, pb, db)
    odds = to_call / max(1, pot_before + to_call)
    ob = 0 if not facing else 1 if odds < 0.25 else 2 if odds < 0.4 else 3
    return (street, facing, rb, ob)


def strength_bins(board, dead) -> dict:
    """combo index -> (strength decile, draw kind)."""
    if len(board) < 3:
        return {i: (min(9, int(p * 10)), 0) for i, (h, p) in enumerate(combos()) if not (set(h) & dead)}
    st = board_strength(tuple(board), frozenset(dead))
    return {i: (min(9, int(v * 10)), draw_kind(combos()[i][0], board)) for i, v in st.items()}


class Tables:
    """Hierarchically smoothed P(action | context, strength, draw, style) from counts."""

    def __init__(self, counts: dict, temp: float = 1.0, lam: float = 0.5, meta: dict | None = None):
        self.counts = counts  # key string -> [f, c, r]
        self.temp, self.lam, self.meta = temp, lam, meta or {}
        self._cache: dict = {}

    @staticmethod
    def keys(ctx, sbin, draw, style):
        """Finest first: (ctx, strength, draw, style) -> (ctx, strength, draw) -> (ctx coarse, strength)
        -> (street, facing, strength) -> (street, facing)."""
        street, facing = ctx[0], ctx[1]
        return [f"{ctx}|{sbin}|{draw}|{style}", f"{ctx}|{sbin}|{draw}", f"{ctx[:3]}|{sbin}",
                f"({street}, {facing})|{sbin}", f"({street}, {facing})"]

    def prob(self, ctx, sbin, draw, style) -> dict:
        k = (ctx, sbin, draw, style)
        if k in self._cache:
            return self._cache[k]
        chain = self.keys(ctx, sbin, draw, style)[::-1]  # coarsest first
        p = {a: 1 / 3 for a in ACTS}
        for key in chain:
            c = self.counts.get(key)
            if c:
                n = sum(c)
                p = {a: (c[j] + PSEUDO * p[a]) / (n + PSEUDO) for j, a in enumerate(ACTS)}
        if ctx[1] == 0:  # checking is free: no fold
            z = p["c"] + p["r"]
            p = {"c": p["c"] / z, "r": p["r"] / z}
        self._cache[k] = p
        return p

    @classmethod
    def load(cls, path: str) -> Tables:
        d = json.load(open(path))
        return cls(d["counts"], d.get("temp", 1.0), d.get("lam", 0.5), d.get("meta"))


def add_count(counts, ctx, sbin, draw, style, act):
    j = ACTS.index(act)
    for key in Tables.keys(ctx, sbin, draw, style):
        counts[key][j] += 1


def new_counts():
    return defaultdict(lambda: [0, 0, 0])


def build_ranges(obs, stats_of, tables: Tables, arm: str, temp: float | None = None, lam: float | None = None):
    """Ranges (combo index -> probability) for every live opponent of `obs`, under arm P / S / A / K.
    stats_of(seat) -> (vpip estimate, hands seen) from the observer's own counts (public information)."""
    temp = tables.temp if temp is None else temp
    lam = tables.lam if lam is None else lam
    mine = set(obs.hole)
    opp = [s for s in range(obs.n_players) if s != obs.seat]
    post = arm in ("A", "K")
    logw = {s: defaultdict(float) for s in opp}
    logw_p = {s: defaultdict(float) for s in opp} if arm == "K" else None
    raises = defaultdict(int)
    style = {}
    for s in opp:
        v, n = stats_of(s)
        style[s] = vpip_band(v) if (arm != "P" and n >= MIN_STYLE_HANDS) else -1
    start = obs.start_stacks or obs.stacks
    bins_cache = {}
    for e in obs.history:
        nb = 0 if e.street == 0 else 2 + e.street
        board = tuple(obs.board[:nb])
        if e.seat in logw and e.kind != "f" and (e.street == 0 or post):
            dead = frozenset(mine | set(board))
            if (board, dead) not in bins_cache:
                bins_cache[(board, dead)] = strength_bins(board, dead)
            bins = bins_cache[(board, dead)]
            ctx = context(e.street, e.to_call, raises[e.street], obs.position(e.seat),
                          start[e.seat] / max(1, obs.bb), e.pot_before)
            for i, (sb, dr) in bins.items():
                p = tables.prob(ctx, sb, dr, style[e.seat]).get(e.kind, 1e-3)
                logw[e.seat][i] += temp * math.log(max(p, 1e-6))
                if logw_p is not None and e.street == 0:
                    pp = tables.prob(ctx, sb, dr, -1).get(e.kind, 1e-3)
                    logw_p[e.seat][i] += temp * math.log(max(pp, 1e-6))
        if e.kind == "r":
            raises[e.street] += 1
    dead_all = mine | set(obs.board)
    live = [i for i, (h, _) in enumerate(combos()) if not (set(h) & dead_all)]
    out = {}
    for s in opp:
        if not obs.active[s]:
            continue
        out[s] = _normalise(logw[s], live)
        if logw_p is not None:
            q = _normalise(logw_p[s], live)
            out[s] = {i: lam * out[s][i] + (1 - lam) * q[i] for i in live}
        n = len(live)
        out[s] = {i: (1 - EPS) * v + EPS / n for i, v in out[s].items()}
    return out


def _normalise(lw, live):
    m = max((lw.get(i, 0.0) for i in live), default=0.0)
    w = {i: math.exp(lw.get(i, 0.0) - m) for i in live}
    z = sum(w.values()) or 1.0
    return {i: v / z for i, v in w.items()}
