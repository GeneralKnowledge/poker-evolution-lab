"""Range v3: self-checking uncertainty (user go 22 Dec 12:10, after v2 failed held-out: overconfident on players
it reads badly).

Same fitted likelihood tables as v2 (arm A), but for each opponent the observer keeps a small Bayesian mixture over
how sharply to trust them: tempers tau in TAUS (1 = the fitted likelihood, 0 = actions say nothing about cards).
Every public action of that player is first PREDICTED under each tempered model (the predictive probability
sum_h range_tau(h) * q_tau(action | h)), and each temper's weight is multiplied by how well it predicted it.
A player the model predicts well keeps a sharp read; a random or unfamiliar player drifts to a cautious one.
Old evidence fades by FORGET per action, so a player who changes is re-checked.

Public information only: the observer's own cards, the board, and the public actions it saw.
"""
from __future__ import annotations

import math
from collections import defaultdict

from .ranges import EPS, combos
from .ranges_v2 import MIN_STYLE_HANDS, Tables, context, strength_bins, vpip_band

TAUS = (1.0, 0.5, 0.25, 0.0)
PRIOR = (0.4, 0.3, 0.2, 0.1)
FORGET = 0.98


def _tempered(p: dict, tau: float) -> dict:
    if tau == 1.0:
        return p
    q = {a: max(v, 1e-6) ** tau for a, v in p.items()}
    z = sum(q.values())
    return {a: v / z for a, v in q.items()}


class SelfCheck:
    def __init__(self, tables: Tables, taus=TAUS, prior=PRIOR, forget=FORGET, style=True):
        self.t, self.taus, self.forget, self.style = tables, taus, forget, style
        self.logprior = [math.log(p) for p in prior]
        self.player_lw: dict = {}  # name -> per-tau log weights (accumulated over hands)
        self.hand_key = None
        self.done = 0
        self.lw: dict = {}  # seat -> tau index -> {combo: log weight} (this hand)
        self.raises = defaultdict(int)
        self.bins: dict = {}

    def _new_hand(self, key, obs):
        self.hand_key, self.done = key, 0
        self.raises = defaultdict(int)
        mine = set(obs.hole)
        live = [i for i, (h, _) in enumerate(combos()) if not (set(h) & mine)]
        self.lw = {s: [dict.fromkeys(live, 0.0) for _ in self.taus] for s in range(obs.n_players) if s != obs.seat}

    def observe(self, obs, stats_of, hand_key) -> None:
        """Process every public action not yet seen this hand. stats_of(seat) -> (vpip estimate, hands seen)."""
        if hand_key != self.hand_key:
            self._new_hand(hand_key, obs)
        mine = set(obs.hole)
        start = obs.start_stacks or obs.stacks
        for e in obs.history[self.done:]:
            if e.seat in self.lw:
                nb = 0 if e.street == 0 else 2 + e.street
                board = tuple(obs.board[:nb])
                dead = frozenset(mine | set(board))
                if (board, dead) not in self.bins:
                    self.bins = {(board, dead): strength_bins(board, dead)}  # one board at a time
                bins = self.bins[(board, dead)]
                ctx = context(e.street, e.to_call, self.raises[e.street], obs.position(e.seat),
                              start[e.seat] / max(1, obs.bb), e.pot_before)
                v, n = stats_of(e.seat)
                sty = vpip_band(v) if (self.style and n >= MIN_STYLE_HANDS) else -1
                name = obs.players[e.seat]
                plw = self.player_lw.setdefault(name, list(self.logprior))
                for k, tau in enumerate(self.taus):
                    lw = self.lw[e.seat][k]
                    for i in [i for i in lw if i not in bins]:  # combos now blocked by the board
                        del lw[i]
                    m = max(lw.values())
                    z = sum(math.exp(x - m) for x in lw.values())
                    pred, newlw = 0.0, {}
                    for i, x in lw.items():
                        sb, dr = bins[i]
                        q = _tempered(self.t.prob(ctx, sb, dr, sty), tau).get(e.kind, 1e-6)
                        pred += math.exp(x - m) / z * q
                        newlw[i] = x + math.log(max(q, 1e-9))
                    self.lw[e.seat][k] = newlw
                    plw[k] = self.forget * plw[k] + (1 - self.forget) * self.logprior[k] + math.log(max(pred, 1e-9))
                if e.kind == "f":
                    del self.lw[e.seat]
            if e.kind == "r":
                self.raises[e.street] += 1
        self.done = len(obs.history)

    def weights(self, name) -> list[float]:
        plw = self.player_lw.get(name, self.logprior)
        m = max(plw)
        w = [math.exp(x - m) for x in plw]
        z = sum(w)
        return [x / z for x in w]

    def ranges(self, obs) -> dict:
        """Mixture range (combo -> probability) for every live opponent, after observe(obs, ...)."""
        dead = set(obs.hole) | set(obs.board)
        out = {}
        for s, per in self.lw.items():
            if not obs.active[s]:
                continue
            w = self.weights(obs.players[s])
            live = [i for i in per[0] if not (set(combos()[i][0]) & dead)]
            mix = dict.fromkeys(live, 0.0)
            for k, lw in enumerate(per):
                m = max(lw[i] for i in live)
                e = {i: math.exp(lw[i] - m) for i in live}
                z = sum(e.values())
                for i in live:
                    mix[i] += w[k] * e[i] / z
            n = len(live)
            out[s] = {i: (1 - EPS) * v + EPS / n for i, v in mix.items()}
        return out
