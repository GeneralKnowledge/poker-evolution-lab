"""Candidate F1 (milestone 5, user 22 Dec 15:06): short-stack first-in shove-or-fold on top of L1.1.

Audit (experiments/m5_first_in_audit.md): first in, L1.1 opens 2.2 bb whatever its stack from 8 to 20 bb and
never shoves; opening small where all in is better is 65% of its first-in ICM regret.

This candidate changes ONLY that spot: pre-flop, nobody has voluntarily put chips in before us (first in), we
are not the small blind (and not heads-up), and the effective stack (ours against the largest stack still to
act) is at most `max_bb` big blinds. Then: all in with the top-w of hands, fold the rest, where w is the
push/fold width already used to model opponents' shoves (`icm0.shove_width` for our effective stack and
position) times `scale`. No small open in that spot. Everything else, including the small blind, every spot
facing action and every post-flop decision, is L1.1 (`e1b_hu_sc`) unchanged.

    make("e1b_hu_f1", seed)              defaults (max_bb and scale frozen in the pre-registration)
    make("e1b_hu_f1:11:1.0", seed)       max_bb 11, scale 1.0 (dev arms)
"""
from __future__ import annotations

from ..environment.actions import FOLD, RAISE, Action
from .icm0 import position, shove_width
from .l1_shovecall import ShoveCallAgent
from .scenario_pop import pct

DEFAULT_MAX_BB = 11.0
DEFAULT_SCALE = 1.0


class FirstInShoveAgent(ShoveCallAgent):
    name = "e1b_hu_f1"

    def __init__(self, seed: int = 0, max_bb: float = DEFAULT_MAX_BB, scale: float = DEFAULT_SCALE, **kw):
        super().__init__(seed, **kw)
        self.max_bb, self.f1_scale = max_bb, scale
        self.counts.update({"f1_spots": 0, "f1_shoves": 0, "f1_folds": 0})

    def _first_in_eff_bb(self, obs):
        """Effective stack in bb if this is a first-in spot outside the small blind, else None."""
        n = obs.n_players
        if n <= 2 or obs.street != 0:
            return None
        if any(e.kind == "r" or (e.kind == "c" and e.to_call > 0) for e in obs.street_events()):
            return None
        pos = position(obs.seat, n)
        if pos in ("SB", "BB", "HU"):
            return None
        # players still to act after us this hand (blinds included): seats after ours up to the big blind
        behind = []
        s = obs.seat
        for _ in range(n - 1):
            s = (s + 1) % n
            if obs.active[s]:
                behind.append(obs.stacks[s] + obs.bets[s])
            if pos != "BB" and s == 1:
                break
        mine = obs.my_stack + obs.my_bet
        eff = min(mine, max(behind)) if behind else mine
        return eff / obs.bb

    def _preflop(self, obs):
        eff = self._first_in_eff_bb(obs)
        if eff is None or eff > self.max_bb:
            return super()._preflop(obs)
        self.counts["f1_spots"] += 1
        w = shove_width(eff, position(obs.seat, obs.n_players), self.f1_scale)
        p = pct(obs.hole)
        self.last = {"street": 0, "mode": "first-in shove/fold", "eff_bb": round(eff, 1), "width": round(w, 3),
                     "hand_pct": round(p, 3)}
        if p >= 1 - w and obs.can_raise:
            self.counts["f1_shoves"] += 1
            self.last["why"] = "all in: first in, short effective stack, hand inside the push/fold width"
            return Action(RAISE, obs.max_raise_to)
        self.counts["f1_folds"] += 1
        self.last["why"] = "fold: first in, short effective stack, hand outside the push/fold width"
        return Action(FOLD) if obs.can_fold else super()._preflop(obs)
