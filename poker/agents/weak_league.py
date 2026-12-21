"""Weak Player League: frozen recreational-player profiles (user spec 2026-12-21 11:57Z).

Five profiles of common recreational mistakes, built on the ProfileAgent knobs (preflop vpip/pfr, post-flop
value threshold `vthr`, calling threshold `cthr`, bluff / barrel / bluff-raise frequencies, bet size).
Frozen before any agent is evaluated against them; nothing is tuned on them. Spec "weak:<name>".

  station   calling station: calls too much, rarely folds, rarely bets or bluffs
  passive   loose passive: enters too many pots by limping/calling, rarely takes the initiative
  lag       loose-aggressive amateur: too many hands, raises and bluffs far too often, big sizes
  fitfold   fit-or-fold: enters pots, gives up when it misses (folds to most bets), small bets when it hits
  beginner  unpredictable beginner: each hand draws its own tendencies and bet size (from limp-and-call to
            random aggression), so its play is inconsistent but on average loose
"""
from __future__ import annotations

from .profiles import ProfileAgent

WEAK = {
    "station": dict(vpip=0.60, pfr=0.05, vthr=0.82, cthr=0.12, bluff=0.02, barrel=0.0, bluff_raise=0.0, size=0.5),
    "passive": dict(vpip=0.45, pfr=0.07, vthr=0.75, cthr=0.38, bluff=0.04, barrel=0.0, bluff_raise=0.0, size=0.5),
    "lag": dict(vpip=0.55, pfr=0.32, vthr=0.55, cthr=0.35, bluff=0.50, barrel=0.55, bluff_raise=0.15, size=1.2),
    "fitfold": dict(vpip=0.38, pfr=0.12, vthr=0.62, cthr=0.60, bluff=0.05, barrel=0.05, bluff_raise=0.0, size=0.4),
}
BEGINNER_MODES = [  # (weight, params) a beginner switches between hand by hand
    (0.45, dict(vpip=0.55, pfr=0.08, vthr=0.75, cthr=0.20, bluff=0.05, barrel=0.0, bluff_raise=0.0)),
    (0.30, dict(vpip=0.35, pfr=0.15, vthr=0.65, cthr=0.50, bluff=0.10, barrel=0.10, bluff_raise=0.0)),
    (0.25, dict(vpip=0.50, pfr=0.35, vthr=0.50, cthr=0.30, bluff=0.45, barrel=0.40, bluff_raise=0.25)),
]
BEGINNER_SIZES = [0.33, 0.5, 0.75, 1.0, 1.5, 2.5]
NAMES = ["station", "passive", "lag", "fitfold", "beginner"]


class WeakAgent(ProfileAgent):
    def __init__(self, seed: int = 0, kind: str = "station"):
        super().__init__(seed, **(WEAK[kind] if kind != "beginner" else {**BEGINNER_MODES[0][1], "size": 0.75}))
        self.kind = kind
        self.name = f"weak:{kind}"

    def new_hand(self, seat, n):
        super().new_hand(seat, n)
        if self.kind == "beginner":
            r, acc = self.rng.random(), 0.0
            for w, params in BEGINNER_MODES:
                acc += w
                if r <= acc:
                    break
            self.p = {**params, "size": self.rng.choice(BEGINNER_SIZES)}


def make_weak(kind: str, seed: int) -> WeakAgent:
    assert kind in NAMES, kind
    return WeakAgent(seed, kind)
