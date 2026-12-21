"""Calling ranges against a shove, from pot odds: a player calls with every starting hand whose all-in
equity against the shover's (estimated) range is at least the price. Equities per hand class are computed
once per shove-range width (rounded to 0.05) with a fixed seed, so results are deterministic."""
from __future__ import annotations

import functools
import random

from .cards import ALL_CLASSES
from .ranges import equity_vs_ranges

_COMBOS = {c: 6 if len(c) == 2 else 4 if c.endswith("s") else 12 for c in ALL_CLASSES}


def _rep(cls: str) -> list[str]:
    a, b = cls[0], cls[1]
    return [a + "s", b + "s"] if cls.endswith("s") else [a + "s", b + "h"]


@functools.lru_cache(maxsize=None)
def class_equities(shove_width_5: int, samples: int = 300) -> tuple[tuple[float, int], ...]:
    """(equity, combos) of the 169 classes against the top `shove_width_5 * 5`% of hands, best first."""
    rng = random.Random(1000 + shove_width_5)
    w = shove_width_5 / 20
    out = [(equity_vs_ranges(_rep(c), [], [w], samples, rng), _COMBOS[c]) for c in ALL_CLASSES]
    return tuple(sorted(out, reverse=True))


def calling_width(required_equity: float, shove_width: float) -> float:
    """Share of starting combos with at least `required_equity` against a `shove_width` range."""
    k = max(1, min(20, round(shove_width * 20)))
    got = sum(c for e, c in class_equities(k) if e >= required_equity)
    return got / 1326
