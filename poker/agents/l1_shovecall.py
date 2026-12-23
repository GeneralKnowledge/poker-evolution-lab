"""Stack-aware response to a pre-flop shove (candidate C3; milestones M1 / M4-M6 "Stack- and Tournament-Aware
Strategy"; user, 21 Dec 22:12: "fix the 77 vs 6 bb shove leak as a separate candidate ... don't hard-code a call").

The reference decides a call against a pre-flop all-in exactly like a call against an ordinary raise: it gives
the shover the range it assumes for that player's RAISES (a pre-flop-raise width from its opponent model, the
same at 6 bb as at 60 bb), compares equity with chip pot odds plus a 0.03 margin out of position, and samples
equity with 150 draws. A short-stack shove is a different action: its range depends on the shover's stack and
position (shoving any pair at 3-6 bb is ordinary), and the cost of calling depends on tournament equity.

This candidate changes ONLY that spot: facing a single all-in pre-flop raise with nobody else in voluntarily.
  shover's range   top-X% with X = push/fold width for the shover's stack in big blinds and position
                   (`icm0.shove_width`: ~1/sqrt(depth) around a 10 bb anchor, e.g. CO 28% / BTN 40% / SB 55% at
                   10 bb, wider when shorter), times `scale` (1 = population prior; no reads in this candidate)
  equity           `samples` Monte Carlo draws against that range (default 1000)
  decision         call iff E[tournament equity | call] > E[tournament equity | fold] (ICM over the hand's end
                   stacks); chip EV of the call is computed and recorded beside it
Everything else, including our own shoves and every multiway or non-all-in spot, is the reference's.

    make("e1b_hu_sc", seed)            scale 1.0
    make("e1b_hu_sc:0.7", seed)        assumes shovers 30% tighter (sensitivity arm only)
"""
from __future__ import annotations

from ..environment.actions import CALL, FOLD, Action
from ..strategy.ranges import equity_vs_ranges
from .e1b_hu import E1BHUAgent
from .icm0 import position, shove_width
from .regime_agent import RegimeEVAgent


class ShoveCallAgent(E1BHUAgent):
    name = "e1b_hu_sc"
    _lone_shover = RegimeEVAgent._lone_shover
    _contrib = RegimeEVAgent._contrib
    _allin = RegimeEVAgent._allin
    _pot_to = RegimeEVAgent._pot_to
    _u = RegimeEVAgent._u

    def __init__(self, seed: int = 0, scale: float = 1.0, eq_samples: int = 1000, **kw):
        super().__init__(seed, **kw)
        self.scale, self.eq_samples = scale, eq_samples
        self.counts = {"shove_spots": 0, "calls": 0, "folds": 0}

    def _preflop(self, obs):
        v = self._lone_shover(obs)
        if v is None:
            return super()._preflop(obs)
        self.counts["shove_spots"] += 1
        shove_bb = obs.start_stacks[v] / obs.bb
        w = shove_width(shove_bb, position(v, obs.n_players), self.scale)
        eq = equity_vs_ranges(obs.hole, [], [w], self.eq_samples, self.rng)
        win, lose = self._allin(obs, v)
        uw, ul, uf = self._u(obs, win), self._u(obs, lose), self._u(obs, self._pot_to(obs, v))
        ev_call = eq * uw + (1 - eq) * ul
        pot_after = obs.pot + obs.to_call
        chip_ev_bb = (eq * pot_after - obs.to_call) / obs.bb
        self.last = {"street": 0, "mode": "shove response", "shove_bb": round(shove_bb, 1),
                     "shover_pos": position(v, obs.n_players), "width": round(w, 3), "eq": round(eq, 3),
                     "eq_needed_icm": round((uf - ul) / (uw - ul), 3) if uw > ul else 1.0,
                     "eq_needed_chips": round(obs.to_call / pot_after, 3), "chip_ev_bb": round(chip_ev_bb, 2),
                     "ev_call": round(ev_call, 4), "ev_fold": round(uf, 4)}
        if ev_call > uf:
            self.counts["calls"] += 1
            self.last["why"] = "call: tournament equity of calling the shover's stack-aware range exceeds folding"
            return Action(CALL)
        self.counts["folds"] += 1
        self.last["why"] = "fold: tournament equity of calling the shover's stack-aware range is below folding"
        return Action(FOLD)
