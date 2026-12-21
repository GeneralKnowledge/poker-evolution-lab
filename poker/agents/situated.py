"""E1-B + heads-up fix reading the Level 1 situation object (step 2A).

Plays exactly like the frozen Level 1 reference ("e1b_hu"): the situation object is built from the same
observation before every decision, stored with the decision, and used as the gatekeeper. If the observation
cannot be trusted (`SituationError`) the agent never guesses: it takes a verified legal action (check when
checking is free, otherwise fold) or, with on_error="stop", raises so the harness stops in a controlled way.
Later steps (2B stack-aware preflop onwards) read their inputs from `self.situation`.
"""
from __future__ import annotations

from ..environment.actions import CALL, FOLD, Action
from ..environment.observations import Obs
from ..situation import Situation, SituationError, as_record, build
from .e1b_hu import E1BHUAgent

SUMMARY = ("position", "street", "stage", "band", "band_smallest", "own_band", "eff_largest_bb", "eff_smallest_bb",
           "spr", "n_in_hand", "multiway", "to_act_after", "pot_odds", "facing_allin")


class SituatedE1BHUAgent(E1BHUAgent):
    name = "e1b_hu_sit"

    def __init__(self, seed: int = 0, on_error: str = "fallback", **kw):
        super().__init__(seed, **kw)
        assert on_error in ("fallback", "stop")
        self.on_error = on_error
        self.situation: Situation | None = None
        self.errors: list[tuple[str, str]] = []

    def act(self, obs: Obs) -> Action:
        try:
            sit = build(obs)
        except SituationError as e:
            self.situation = None
            self.errors.append((e.kind, e.detail))
            if self.on_error == "stop":
                raise
            self.last = {"why": "situation_error", "error": e.kind, "detail": e.detail}
            return Action(CALL) if obs.to_call == 0 or not obs.can_fold else Action(FOLD)
        self.situation = sit
        a = super().act(obs)
        self.last["situation"] = {k: getattr(sit, k) for k in SUMMARY}
        return a

    def situation_record(self) -> dict | None:
        return as_record(self.situation) if self.situation else None
