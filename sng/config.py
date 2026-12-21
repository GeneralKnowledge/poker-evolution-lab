"""Sit & Go configuration: entrants, starting stack, blind/ante schedule, payouts.

Levels advance by hands played (a simulator has no clock). After the last listed level the blinds and
antes keep doubling every `hands_per_level` hands, so every tournament ends.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class Level:
    sb: int
    bb: int
    ante: int = 0  # per player (PokerKit 0.7.8 ignores big-blind antes given as {seat: amount}, so none here)


# Single-table turbo-like structure: 1500 chips (75 bb at level 1), antes from level 5.
STANDARD_LEVELS = (
    Level(10, 20), Level(15, 30), Level(25, 50), Level(50, 100),
    Level(75, 150, 15), Level(100, 200, 25), Level(150, 300, 25), Level(200, 400, 50),
    Level(300, 600, 75), Level(400, 800, 100), Level(600, 1200, 150), Level(800, 1600, 200),
    Level(1000, 2000, 250), Level(1500, 3000, 400), Level(2000, 4000, 500),
)
NOANTE_LEVELS = tuple(Level(lv.sb, lv.bb, 0) for lv in STANDARD_LEVELS)

# Deep six-player structure (user, 21 Dec 21:04: rank structures by STARTING EFFECTIVE DEPTH, target 150-300 bb
# with regular, not hyper-turbo, blind increases). Blinds rise ~25-35% per level, antes from level 7, and 15
# hands per level (roughly a 10-15 minute online level at six-max). Same schedule for every deep preset; the
# starting stack sets the depth.
DEEP_LEVELS = (
    Level(10, 20), Level(15, 30), Level(20, 40), Level(25, 50), Level(30, 60), Level(40, 80),
    Level(50, 100, 10), Level(60, 120, 15), Level(80, 160, 20), Level(100, 200, 25), Level(125, 250, 30),
    Level(150, 300, 40), Level(200, 400, 50), Level(250, 500, 60), Level(300, 600, 75), Level(400, 800, 100),
    Level(500, 1000, 125), Level(600, 1200, 150), Level(800, 1600, 200), Level(1000, 2000, 250),
)


@dataclass(frozen=True)
class SNGConfig:
    name: str = "standard"
    entrants: int = 6
    stack: int = 1500
    levels: tuple[Level, ...] = STANDARD_LEVELS
    hands_per_level: int = 10
    payouts: tuple[float, ...] = (0.5, 0.3, 0.2)  # share of the prize pool by finishing place
    buy_in: float = 1.0  # prize pool = entrants * buy_in; results are reported in buy-ins
    allin_samples: int = 300  # Monte Carlo samples for all-in-adjusted chip results
    max_hands: int = 3000  # safety stop; reaching it is an error, never a result

    @property
    def starting_depth_bb(self) -> float:
        """Starting stack in big blinds of level 1: how structures are ranked, not by chips on screen."""
        return self.stack / self.levels[0].bb

    def level(self, hand_no: int) -> Level:
        k = hand_no // self.hands_per_level
        if k < len(self.levels):
            return self.levels[k]
        last = self.levels[-1]
        f = 2 ** (k - len(self.levels) + 1)
        return Level(last.sb * f, last.bb * f, last.ante * f)

    @property
    def prize_pool(self) -> float:
        return self.entrants * self.buy_in

    def prizes(self) -> list[float]:
        """Prize for places 1..entrants (zero outside the money)."""
        p = [s * self.prize_pool for s in self.payouts]
        return p + [0.0] * (self.entrants - len(p))

    def to_dict(self) -> dict:
        d = asdict(self)
        d["levels"] = [[lv.sb, lv.bb, lv.ante] for lv in self.levels]
        return d

    @staticmethod
    def from_dict(d: dict) -> "SNGConfig":
        d = dict(d)
        d["levels"] = tuple(Level(*x) for x in d["levels"])
        d["payouts"] = tuple(d["payouts"])
        return SNGConfig(**d)


PRESETS = {
    "standard": SNGConfig(),
    "noante": SNGConfig(name="noante", levels=NOANTE_LEVELS),
    # Heads-up freezeout: two entrants, winner takes all (ICM = chips), same stack and schedule.
    "hu": SNGConfig(name="hu", entrants=2, payouts=(1.0,)),
    # Deep six-player SNGs: 150 / 200 / 300 bb, 50/30/20; and 200 bb with 65/35.
    "deep150": SNGConfig(name="deep150", stack=3000, levels=DEEP_LEVELS, hands_per_level=15),
    "deep200": SNGConfig(name="deep200", stack=4000, levels=DEEP_LEVELS, hands_per_level=15),
    "deep300": SNGConfig(name="deep300", stack=6000, levels=DEEP_LEVELS, hands_per_level=15),
    "deep200_6535": SNGConfig(name="deep200_6535", stack=4000, levels=DEEP_LEVELS, hands_per_level=15,
                              payouts=(0.65, 0.35)),
}


def by_depth() -> list[tuple[str, float]]:
    """Presets ranked by starting effective depth (big blinds), deepest first."""
    return sorted(((k, c.starting_depth_bb) for k, c in PRESETS.items()), key=lambda x: -x[1])

__all__ = ["Level", "SNGConfig", "PRESETS", "STANDARD_LEVELS", "NOANTE_LEVELS", "DEEP_LEVELS", "by_depth"]
