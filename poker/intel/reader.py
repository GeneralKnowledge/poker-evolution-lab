"""Opponent reader: next-action models built only from public hand results (PublicResult).

Contexts bucket each decision by street, position class and what the actor faced. Models predict the actor's
action class (f = fold, c = check/call, r = bet/raise) among the classes legal in that spot. Every model is
online: `predict` uses only what was observed before, `observe` adds a finished hand.

Models
  PopulationModel   one Dirichlet per context, pooled over all players
  IndividualModel   per player per context, shrunk to the population model with strength k
  DecayModel        IndividualModel with exponentially forgotten counts (tracks style changes)
  SwitchDetector    likelihood-ratio test: recent window vs the player's long-run model
"""
from __future__ import annotations

import math
from collections import defaultdict, deque

ACTIONS = ("f", "c", "r")


def position_class(seat: int, n: int) -> str:
    if seat <= 1:
        return "blind"
    return "late" if seat >= n - 2 else "early"


def context(ev, n: int, bb: int) -> tuple:
    """(street, position class, facing) for one public Event."""
    if ev.to_call <= 0:
        facing = "none"
    elif ev.street == 0 and ev.to_call <= bb:
        facing = "blind"  # unopened pot preflop: only the blinds to call
    else:
        rel = ev.to_call / max(1, ev.pot_before)
        facing = "small" if rel <= 0.4 else "medium" if rel <= 0.8 else "large"
    return ev.street, position_class(ev.seat, n), facing


def legal_classes(ctx) -> tuple:
    return ("c", "r") if ctx[2] == "none" else ACTIONS


def decisions(result):
    """(player name, context, action class) for every action in a finished hand, in order."""
    out = []
    for ev in result.history:
        ctx = context(ev, result.n_players, result.bb)
        a = ev.kind if ev.kind in ACTIONS else "c"
        if a not in legal_classes(ctx):
            a = "c"
        out.append((result.players[ev.seat], ctx, a))
    return out


def _norm(counts: dict, legal) -> dict:
    z = sum(counts[a] for a in legal)
    return {a: counts[a] / z for a in legal}


class PopulationModel:
    def __init__(self, alpha: float = 1.0):
        self.alpha = alpha
        self.c = defaultdict(lambda: defaultdict(float))

    def predict(self, player, ctx):
        legal = legal_classes(ctx)
        c = self.c[ctx]
        return _norm({a: c[a] + self.alpha for a in legal}, legal)

    def observe(self, player, ctx, a):
        self.c[ctx][a] += 1


class IndividualModel:
    def __init__(self, pop: PopulationModel, k: float = 20.0, decay: float = 1.0):
        self.pop, self.k, self.decay = pop, k, decay
        self.c = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))  # player -> ctx -> action
        self.n_obs = defaultdict(int)

    def predict(self, player, ctx):
        legal = legal_classes(ctx)
        prior = self.pop.predict(player, ctx)
        c = self.c[player][ctx]
        n = sum(c[a] for a in legal)
        return {a: (c[a] + self.k * prior[a]) / (n + self.k) for a in legal}

    def observe(self, player, ctx, a):
        if self.decay < 1.0:
            for cc in self.c[player].values():
                for x in cc:
                    cc[x] *= self.decay
        self.c[player][ctx][a] += 1
        self.n_obs[player] += 1


class SwitchDetector:
    """Alarm when the last `window` actions of a player are much better explained by a model fitted to that window
    than by the player's long-run model (both shrunk to the population). Threshold in nats."""

    def __init__(self, pop: PopulationModel, window: int = 60, threshold: float = 12.0, k: float = 20.0):
        self.pop, self.window, self.threshold, self.k = pop, window, threshold, k
        self.long = IndividualModel(pop, k)
        self.recent = defaultdict(lambda: deque(maxlen=window))

    def observe(self, player, ctx, a):
        self.long.observe(player, ctx, a)
        self.recent[player].append((ctx, a))

    def score(self, player) -> float:
        rec = self.recent[player]
        if len(rec) < self.window:
            return 0.0
        local = IndividualModel(self.pop, self.k)
        for ctx, a in rec:
            local.observe(player, ctx, a)
        ll_local = sum(math.log(local.predict(player, ctx)[a]) for ctx, a in rec)
        ll_long = sum(math.log(self.long.predict(player, ctx)[a]) for ctx, a in rec)
        return ll_local - ll_long

    def alarm(self, player) -> bool:
        return self.score(player) > self.threshold

    def reset(self, player):
        """After an alarm: restart the long-run model from the recent window."""
        self.long.c[player].clear()
        for ctx, a in self.recent[player]:
            self.long.c[player][ctx][a] += 1


class ChangePointModel:
    """Bayesian online change-point model (Adams & MacKay 2007) per player.

    Each hypothesis is a segment start; within a segment the player's actions follow per-context Dirichlet
    counts shrunk to the population (strength k). A change happens before any observation with probability
    `hazard`. Hypotheses are pruned to the `keep` most probable. Prediction mixes all segments.
    `recent_change(player, within)` = posterior probability that the current segment is shorter than `within`
    observations.
    """

    def __init__(self, pop: PopulationModel, k: float = 20.0, hazard: float = 1 / 2000, keep: int = 25):
        self.pop, self.k, self.h, self.keep = pop, k, hazard, keep
        self.hyp = defaultdict(lambda: [[1.0, 0, defaultdict(lambda: defaultdict(float))]])  # [w, length, counts]
        self.t = defaultdict(int)  # observations since the start of known history (or the last accepted change)

    def _pred(self, counts, ctx, legal, prior):
        c = counts[ctx]
        n = sum(c[a] for a in legal)
        return {a: (c[a] + self.k * prior[a]) / (n + self.k) for a in legal}

    def predict(self, player, ctx):
        legal = legal_classes(ctx)
        prior = self.pop.predict(player, ctx)
        hs = self.hyp[player]
        out = {a: 0.0 for a in legal}
        for w, _, counts in hs:
            p = self._pred(counts, ctx, legal, prior)
            for a in legal:
                out[a] += w * (1 - self.h) * p[a]
        for a in legal:
            out[a] += self.h * prior[a]  # a change right now: fresh segment
        return out

    def observe(self, player, ctx, a):
        legal = legal_classes(ctx)
        prior = self.pop.predict(player, ctx)
        hs = self.hyp[player]
        grown, cp = [], 0.0
        for w, n, counts in hs:
            p = self._pred(counts, ctx, legal, prior)[a]
            grown.append([w * (1 - self.h) * p, n + 1, counts])
            cp += w * self.h * prior[a]
        fresh = defaultdict(lambda: defaultdict(float))
        grown.append([cp, 1, fresh])
        z = sum(g[0] for g in grown)
        for g in grown:
            g[0] /= z
            g[2][ctx][a] += 1  # every segment, including the new one, now contains this action
        grown.sort(key=lambda g: -g[0])
        grown = grown[: self.keep]
        z = sum(g[0] for g in grown)
        for g in grown:
            g[0] /= z
        self.hyp[player] = grown
        self.t[player] += 1

    def recent_change(self, player, within: int = 30) -> float:
        """Posterior that a change happened within the last `within` observations. The segment that starts at the
        beginning of known history is not a change, so it never counts (a new opponent is not a switch)."""
        t = self.t[player]
        return sum(w for w, n, _ in self.hyp[player] if n < within and n < t)

    def accept_change(self, player):
        """Collapse to the most probable segment and treat its start as the new beginning of known history,
        so the same change does not fire again."""
        best = max(self.hyp[player], key=lambda g: g[0])
        self.hyp[player] = [[1.0, best[1], best[2]]]
        self.t[player] = best[1]
