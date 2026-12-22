"""Personalities for self-play (user, 22 Dec: "they shouldn't be rigid personalities; they should be capable
of switching tendencies contextually").

  A  fundamentally sound, conservative      style:tight           (E1 engine, tight genome, adapts to opponents)
  B  aggressive, high pressure              style:aggressive
  C  loose caller, poor discipline          arch:sticky_with_big_folds   (sunk-cost calls, occasional big folds)
  D  deceptive, variable sizing             adv:sizer             (big with bluffs, small with value)
  E  competent, context-sensitive           icm0                  (E1 engine + ICM push/fold and calls)
  F  mixed tendencies, changes with stack   persona:F             (DepthShifter below)

Contextual triggers already built into the existing agents (A, B, E read opponents; C fires its traits on
situations; D's sizes depend on its hand) are kept. F is new: its style is a function of its own depth and the
tournament stage, so the same player is careful deep, loose-passive in the middle and a pressure player short
or as a big stack on the bubble.

Every persona reports what it is doing for scoring only (never shown to the agent under test): F logs
`switch_log` (hand, mode, trigger) and `truth` (hand, mode) like the scenario population.
"""
from __future__ import annotations

from poker.agents.adversarial_pop import _Moded
from poker.agents.genome import STARTING_STYLES
from tournaments.opponents import make as _make

PERSONAS = {
    "A": ("style:tight", "fundamentally sound, conservative"),
    "B": ("style:aggressive", "aggressive, high pressure"),
    "C": ("arch:sticky_with_big_folds", "loose caller, poor discipline (sunk cost, occasional big folds)"),
    "D": ("adv:sizer", "deceptive, variable sizing (big = bluff, small = value)"),
    "E": ("icm0", "competent, context-sensitive (ICM push/fold, reads opponents)"),
    "F": ("persona:F", "mixed tendencies, changes with stack depth and stage"),
}

LOOSE_PASSIVE = {"looseness": 2.0, "aggression": 0.15, "bluff": 0.03, "call": 0.08, "position": 0.2, "exploit": 0.3}


class DepthShifter(_Moded):
    """Persona F. Mode by its own stack in big blinds and the stage, re-read every hand:
        >= 40 bb                 'tight'           careful when deep
        15-40 bb                 'loose_passive'   enters many pots, calls, rarely raises
        < 15 bb                  'aggressive'      pressure: opens wide, bets big
        bubble with >= 1.5x the average stack -> 'aggressive' (big-stack pressure), whatever the depth
    """
    name = "persona_F"

    def __init__(self, seed: int = 0):
        super().__init__(seed, STARTING_STYLES["tight"])
        self.mode = "tight"
        self.hand_no = 0
        self.truth: list[tuple[int, str]] = []
        self.switch_log: list[tuple[int, str, str]] = []
        self._seen = -1

    def _choose(self, obs) -> tuple[str, str]:
        start = obs.start_stacks or obs.stacks
        bb = max(1, obs.bb)
        mine = start[obs.seat] / bb
        t = obs.tournament or {}
        live = [s for s in start if s > 0]
        avg = sum(live) / max(1, len(live)) / bb
        bubble = bool(t) and t.get("left", 99) == t.get("paid", 3) + 1
        if bubble and mine >= 1.5 * avg:
            return "aggressive", "big stack on the bubble"
        if mine >= 40:
            return "tight", f"deep ({mine:.0f} bb)"
        if mine >= 15:
            return "loose_passive", f"middle ({mine:.0f} bb)"
        return "aggressive", f"short ({mine:.0f} bb)"

    def act(self, obs):
        if self._seen != self.hand_no:
            self._seen = self.hand_no
            mode, why = self._choose(obs)
            if mode != self.mode or not self.switch_log:
                self.switch_log.append((self.hand_no, mode, why))
            if mode == "loose_passive":
                self.mode = mode
                self.genome = dict(LOOSE_PASSIVE)
                from poker.agents.genome import to_params
                self.p = {**self.DEFAULTS, **to_params(self.genome)}
            else:
                self.set_style(mode)
            self.truth.append((self.hand_no, self.mode))
        return super().act(obs)

    def end_hand(self, res):
        super().end_hand(res)
        self.hand_no += 1


def make(spec: str, seed: int, allow_heldout: bool = False):
    """tournaments.opponents.make plus the self-play specs: persona:<A-F> and the bare persona letters."""
    base, _, arg = spec.partition(":")
    if base == "persona":
        if arg == "F":
            return DepthShifter(seed)
        return _make(PERSONAS[arg][0], seed, allow_heldout)
    if base == "o2":  # candidate O2: L1.1 with the fixed-mixture observer as its equity input
        from .candidates.o2 import O2Agent
        return O2Agent(seed)
    if base == "receipt":
        from poker.receipts import ReceiptAgent
        return ReceiptAgent(make(arg, seed, allow_heldout))
    return _make(spec, seed, allow_heldout)
