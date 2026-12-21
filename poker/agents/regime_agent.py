"""Regime-aware EV candidate (M4 using the M3 regime and sizing reads), basic version. Spec `evr[:min_hands]`.

Everything is the basic EV candidate (poker.agents.ev_agent: the Level 1 reference except heads-up post-flop
against a read opponent) plus two uses of the new reads:

1. Facing a single pre-flop shove (one opponent all in, nobody else in voluntarily), with a tournament
   context: the shover's range is a mixture over behavioural states (poker.reads.regime), each a top-X% range
   whose width depends on the shover's stack in big blinds and position (normal = the push/fold width for that
   stack; premium = top 3% when deep; wide = at least 55%). Mixture weights = the shover's regime posterior,
   which already reflects their earlier actions, stack depth when they acted, hands shown and recent change.
   The call is decided by tournament (ICM) equity: call if E[ICM | call] > E[ICM | fold] + margin.
   With fewer than `min_hands` observed hands the posterior is close to the prior and the agent says so: it
   plays the reference's decision (counted, and written into the reason as `guard`).
2. Facing a post-flop bet heads-up: if this opponent's size read is INFORMATIVE (size related to hand strength
   at showdown beyond chance), the range is reweighted by how often hands of each strength class used this
   size; if not informative, size is ignored. "Big = strong", "big = weak" and "big = random" are never
   assumed; only measured.

Every decision records the posterior, widths, equity, equity needed and the evidence count in `last`.
"""
from __future__ import annotations

from ..environment.actions import CALL, FOLD, Action
from ..reads.regime import RegimeRead, SizingRead, entropy, shove_widths, size_bucket
from ..strategy.icm import icm
from ..strategy.ranges import equity_vs_ranges
from .ev_agent import EVAgent
from .icm0 import position, shove_width


class RegimeEVAgent(EVAgent):
    name = "evr"

    def __init__(self, seed: int = 0, min_hands: int = 20, margin: float = 0.005, eq_samples: int = 300, **kw):
        super().__init__(seed, min_hands=min_hands, **kw)
        self.regime, self.sizing = RegimeRead(), SizingRead()
        self.margin, self.eq_samples = margin, eq_samples
        self._start = None
        self.counts.update({"shove_read": 0, "shove_thin": 0, "size_read": 0, "size_ignored": 0})

    def act(self, obs):
        if obs.start_stacks:
            self._start = list(obs.start_stacks)
        return super().act(obs)

    def end_hand(self, result) -> None:
        super().end_hand(result)
        self.regime.update(result, self._start)
        self.sizing.update(result)
        self._start = None

    # -------------------------------------------------------------------- pre-flop: facing a shove
    def _preflop(self, obs):
        v = self._lone_shover(obs)
        if v is None:
            return super()._preflop(obs)
        name = obs.players[v]
        if self.regime.n(name) < self.min_hands:
            self.counts["shove_thin"] += 1
            a = super()._preflop(obs)
            self.last["guard"] = f"reference: thin evidence on shover ({self.regime.n(name)} < {self.min_hands} hands)"
            return a
        self.counts["shove_read"] += 1
        post = self.regime.posterior(name)
        shove_bb = obs.start_stacks[v] / obs.bb
        widths = shove_widths(post, shove_bb, shove_width(shove_bb, position(v, obs.n_players)))
        eq = sum(post[s] * equity_vs_ranges(obs.hole, [], [widths[s]], self.eq_samples, self.rng) for s in post)
        win, lose = self._allin(obs, v)
        uw, ul, uf = self._u(obs, win), self._u(obs, lose), self._u(obs, self._pot_to(obs, v))
        ev_call = eq * uw + (1 - eq) * ul
        self.last = {"street": 0, "why": "", "mode": "shove read", "shover_hands": self.regime.n(name),
                     "regime": {k: round(x, 3) for k, x in post.items()}, "entropy": round(entropy(post), 3),
                     "widths": {k: round(x, 3) for k, x in widths.items()}, "shove_bb": round(shove_bb, 1),
                     "eq": round(eq, 3), "eq_needed": round((uf - ul) / (uw - ul), 3) if uw > ul else 1.0,
                     "ev_call": round(ev_call, 4), "ev_fold": round(uf, 4)}
        if ev_call > uf + self.margin:
            self.last["why"] = "call: equity vs the shover's regime-weighted range above the tournament price"
            return Action(CALL)
        self.last["why"] = "fold: equity vs the shover's regime-weighted range below the tournament price"
        return Action(FOLD)

    def _lone_shover(self, obs):
        if obs.tournament is None or not obs.start_stacks or obs.to_call <= 0:
            return None
        ev_ = obs.street_events()
        raises = [e for e in ev_ if e.kind == "r"]
        if len(raises) != 1:
            return None
        v = raises[0].seat
        if obs.stacks[v] != 0:
            return None
        if any(e.kind == "c" and e.to_call > 0 and e.seat != obs.seat for e in ev_):
            return None  # someone already called: multiway, reference decides
        return v

    def _contrib(self, obs):
        return [obs.start_stacks[s] - obs.stacks[s] for s in range(obs.n_players)]

    def _allin(self, obs, v):
        c = self._contrib(obs)
        h = obs.seat
        H, V = obs.start_stacks[h], obs.start_stacks[v]
        E = min(H, V)
        dead = sum(c[o] for o in range(obs.n_players) if o not in (h, v))
        base = [float(obs.start_stacks[o] - c[o]) for o in range(obs.n_players)]
        win, lose = list(base), list(base)
        win[h], win[v] = H + E + dead, V - E
        lose[h], lose[v] = H - E, V + E + dead
        return win, lose

    def _pot_to(self, obs, w):
        c = self._contrib(obs)
        out = [float(obs.start_stacks[o] - c[o]) for o in range(obs.n_players)]
        out[w] += sum(c)
        return out

    def _u(self, obs, stacks):
        t = obs.tournament
        st = [int(round(s)) for s in stacks]
        if st[obs.seat] <= 0:
            return float(t["prizes"][sum(1 for s in st if s > 0)])
        return icm(st, t["prizes"][:t["left"]])[obs.seat]

    # -------------------------------------------------------------------- post-flop: sizing interpretation
    def _adjust_range(self, obs, o, name, r):
        if obs.to_call <= 0:
            return
        bets = [e for e in obs.street_events() if e.kind == "r"]
        if len(bets) != 1 or bets[0].seat != o:
            return
        rd = self.sizing.read(name)
        if not rd["informative"]:
            self.counts["size_ignored"] += 1
            return
        self.counts["size_read"] += 1
        b = size_bucket(bets[0].amount / max(1, bets[0].pot_before))
        tot_n = sum(rd[k]["n"] for k in ("small", "medium", "big"))
        q = sum(rd[k]["strong"] * rd[k]["n"] for k in ("small", "medium", "big")) / max(1, tot_n)
        qb = rd[b]["strong"]
        q = min(0.95, max(0.05, q))
        st = r.strengths(obs.board, frozenset(set(obs.hole) | set(obs.board)))
        for i in r.w:
            s = st.get(i, 0.5)
            lr = qb / q if s >= 0.7 else (1 - qb) / (1 - q) if s < 0.4 else 1.0
            r.w[i] *= max(0.2, min(5.0, lr))
        self.last_size_read = {"bucket": b, "strong_share": qb, "overall": round(q, 3)}
