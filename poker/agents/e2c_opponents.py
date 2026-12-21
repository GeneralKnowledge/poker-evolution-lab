"""E2-C test opponents (experiments/e2c_prereg.md): unseen stationary types, changing and deceptive players.

None of these is in any classifier's training pool. Each opponent exposes `label`, the ground truth for
the hand it is about to play: a known type name (one of E2-B's 15 TYPES) while it plays exactly like that
type, "drift" while it is between two types, or "other" for a stationary type outside the taxonomy.
Agents never see labels; only the evaluation reads them.

Two disjoint sets: DEV scenarios (thresholds are tuned on these, monitor seeds) and CONFIRM scenarios
(fresh profiles and pairs, used once on confirmation seeds). Spec "e2c:<name>".
"""
from __future__ import annotations

from .base import Agent
from .profiles import PROFILES, ProfileAgent

# ---- unseen stationary types (ProfileAgent parameters) --------------------------------------------
UNSEEN = {
    # dev
    "novel": PROFILES["novel"],
    "limpraise": dict(vpip=0.45, pfr=0.05, vthr=0.60, cthr=0.45, bluff=0.05, barrel=0.0, bluff_raise=0.35, size=0.75),
    "nitbluff": dict(vpip=0.12, pfr=0.10, vthr=0.60, cthr=0.55, bluff=0.75, barrel=0.80, bluff_raise=0.10, size=1.0),
    "overbet": dict(vpip=0.26, pfr=0.20, vthr=0.66, cthr=0.48, bluff=0.20, barrel=0.30, bluff_raise=0.0, size=2.0),
    "sticky": dict(vpip=0.30, pfr=0.22, vthr=0.70, cthr=0.20, bluff=0.15, barrel=0.10, bluff_raise=0.0, size=0.5),
    # confirm (frozen with the prereg, never run before confirmation)
    "passpost": dict(vpip=0.35, pfr=0.04, vthr=0.62, cthr=0.45, bluff=0.55, barrel=0.60, bluff_raise=0.10, size=0.75),
    "tightcall": dict(vpip=0.15, pfr=0.12, vthr=0.66, cthr=0.25, bluff=0.0, barrel=0.0, bluff_raise=0.0, size=0.75),
    "megaraise": dict(vpip=0.30, pfr=0.28, vthr=0.60, cthr=0.50, bluff=0.10, barrel=0.20, bluff_raise=0.0, size=1.5),
    "checkraiser": dict(vpip=0.24, pfr=0.14, vthr=0.75, cthr=0.45, bluff=0.05, barrel=0.0, bluff_raise=0.45, size=0.75),
    "loosevalue": dict(vpip=0.50, pfr=0.30, vthr=0.62, cthr=0.55, bluff=0.0, barrel=0.0, bluff_raise=0.0, size=0.75),
}
UNSEEN_DEV = ["novel", "limpraise", "nitbluff", "overbet", "sticky"]
UNSEEN_CONFIRM = ["passpost", "tightcall", "megaraise", "checkraiser", "loosevalue"]


def _make(spec, seed):
    from tournaments.opponents import make  # local import: tournaments.opponents imports this module
    return make(spec, seed)


class Unseen(ProfileAgent):
    def __init__(self, seed=0, kind="novel"):
        super().__init__(seed, **UNSEEN[kind])
        self.label = "other"


class Regime(Agent):
    """Plays known type A, then B at a random hand in `at` (single change), or alternates A/B with
    phase lengths drawn from `period` (repeated changes). Draws use the agent's own rng."""

    def __init__(self, seed=0, a="station", b="aggressive", at=None, period=None):
        super().__init__(seed)
        self.specs = (a, b)
        self.agents = (_make(a, seed), _make(b, seed + 1))
        self.at, self.period = at, period
        self.hands, self.cur = 0, 0
        self.left = self.rng.randint(*period) if period else None
        self.change = self.rng.randint(*at) if at else None
        self.label = a

    def new_hand(self, seat, n):
        super().new_hand(seat, n)
        if self.period:
            if self.left <= 0:
                self.cur = 1 - self.cur
                self.left = self.rng.randint(*self.period)
            self.left -= 1
        else:
            self.cur = int(self.hands >= self.change)
        self.hands += 1
        self.label = self.specs[self.cur]
        inner = self.agents[self.cur]
        inner.rng = self.rng
        inner.new_hand(seat, n)

    def act(self, obs):
        return self.agents[self.cur].act(obs)

    def end_hand(self, result):
        self.agents[self.cur].end_hand(result)


class Drift(ProfileAgent):
    """Gradual drift: profile parameters move linearly from profile A to profile B over hands
    [start, start + length); start drawn from `at`."""

    def __init__(self, seed=0, a="station", b="aggbal", at=(30, 80), length=150):
        super().__init__(seed, **PROFILES[a])
        self.pa, self.pb, self.names = PROFILES[a], PROFILES[b], (f"profile:{a}", f"profile:{b}")
        self.start, self.length, self.hands = self.rng.randint(*at), length, 0
        self.change = self.start
        self.label = self.names[0]

    def new_hand(self, seat, n):
        super().new_hand(seat, n)
        x = min(1.0, max(0.0, (self.hands - self.start) / self.length))
        self.p = {k: self.pa[k] + x * (self.pb[k] - self.pa[k]) for k in self.pa}
        self.label = self.names[0] if x <= 0 else (self.names[1] if x >= 1 else "drift")
        self.hands += 1


class Noisy(ProfileAgent):
    """Stationary but noisy: every hand each parameter of a known profile is jittered by up to +-`jit`
    (relative). Same distribution all session -> any change alarm is false."""

    def __init__(self, seed=0, base="aggbal", jit=0.4):
        super().__init__(seed, **PROFILES[base])
        self.base, self.jit = PROFILES[base], jit
        self.label = f"profile:{base}"

    def new_hand(self, seat, n):
        super().new_hand(seat, n)
        r = self.rng
        self.p = {k: (v * (1 + self.jit * (2 * r.random() - 1)) if k != "size" else v) for k, v in self.base.items()}
        for k in ("vpip", "pfr", "vthr", "cthr", "bluff", "barrel", "bluff_raise"):
            self.p[k] = min(0.98, max(0.0, self.p[k]))


class Burst(Agent):
    """Deceptive: a known base type that every `gap` hands plays `burst` hands as a different type
    (short, conspicuous episodes meant to mislead a reader). Long-run truth = the base type; the
    episodes are too short to be a strategic change, so alarms on them count as false alarms."""

    def __init__(self, seed=0, base="profile:value", alt="profile:bluffer", gap=(40, 60), burst=(6, 10)):
        super().__init__(seed)
        self.agents = (_make(base, seed), _make(alt, seed + 1))
        self.gap, self.burst = gap, burst
        self.left, self.cur = self.rng.randint(*gap), 0
        self.label = base

    def new_hand(self, seat, n):
        super().new_hand(seat, n)
        if self.left <= 0:
            self.cur = 1 - self.cur
            self.left = self.rng.randint(*(self.burst if self.cur else self.gap))
        self.left -= 1
        inner = self.agents[self.cur]
        inner.rng = self.rng
        inner.new_hand(seat, n)

    def act(self, obs):
        return self.agents[self.cur].act(obs)


# name -> (constructor, kwargs, kind). kind: abrupt | alternating | drift | noisy | deceptive
SCENARIOS = {
    # dev
    "st2man": (Regime, dict(a="profile:station", b="aggressive", at=(80, 180)), "abrupt"),
    "man2st": (Regime, dict(a="aggressive", b="profile:station", at=(80, 180)), "abrupt"),
    "alt": (Regime, dict(a="profile:station", b="aggressive", period=(40, 80)), "alternating"),
    "drift": (Drift, dict(a="station", b="aggbal", at=(30, 80), length=150), "drift"),
    "noisy": (Noisy, dict(base="aggbal", jit=0.4), "noisy"),
    "burst": (Burst, dict(base="profile:value", alt="profile:bluffer", gap=(40, 60), burst=(6, 10)), "deceptive"),
    # confirm (fresh pairs / bases)
    "c_st2man": (Regime, dict(a="station", b="style:aggressive", at=(80, 180)), "abrupt"),
    "c_man2st": (Regime, dict(a="style:aggressive", b="station", at=(80, 180)), "abrupt"),
    "c_alt": (Regime, dict(a="station", b="style:aggressive", period=(50, 90)), "alternating"),
    "c_drift": (Drift, dict(a="value", b="bluffer", at=(30, 80), length=150), "drift"),
    "c_noisy": (Noisy, dict(base="value", jit=0.4), "noisy"),
    "c_burst": (Burst, dict(base="profile:station", alt="aggressive", gap=(50, 70), burst=(5, 8)), "deceptive"),
}
# SNG variants: changes early enough to matter in a 70-120-hand tournament
SNG_SCENARIOS = {
    "sng_st2man": (Regime, dict(a="profile:station", b="aggressive", at=(20, 50)), "abrupt"),
    "sng_man2st": (Regime, dict(a="aggressive", b="profile:station", at=(20, 50)), "abrupt"),
    "sng_alt": (Regime, dict(a="profile:station", b="aggressive", period=(20, 40)), "alternating"),
    "c_sng_st2man": (Regime, dict(a="station", b="style:aggressive", at=(20, 50)), "abrupt"),
    "c_sng_man2st": (Regime, dict(a="style:aggressive", b="station", at=(20, 50)), "abrupt"),
    "c_sng_alt": (Regime, dict(a="station", b="style:aggressive", period=(20, 40)), "alternating"),
}


def make_e2c(args: str, seed: int):
    if args in UNSEEN:
        return Unseen(seed, args)
    cls, kw, _ = {**SCENARIOS, **SNG_SCENARIOS}[args]
    return cls(seed, **kw)
