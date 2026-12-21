"""Action model: P(fold, call/check, raise/bet) for an opponent's next action (M3 stage 3, basic version).

The prediction marginalises the same per-hand policy the card model uses over the current weighted range:
P(a) = sum_h w(h) * pi(a | h). Two simpler baselines are kept beside it for the bench: the population
frequency and the player's own counted frequency (ignoring cards).
"""
from __future__ import annotations

from .ranges import WeightedRange, policy


def predict(rng: WeightedRange, board, dead, street: int, to_call: int, raises_before: int, stats: dict) -> dict:
    st = rng.strengths(board, dead)
    p = rng.probs()
    out: dict = {}
    for i, w in p.items():
        for a, v in policy(st.get(i, 0.5), street, to_call, raises_before, stats).items():
            out[a] = out.get(a, 0.0) + w * v
    z = sum(out.values()) or 1.0
    return {a: v / z for a, v in out.items()}


def stats_only(street: int, to_call: int, stats: dict) -> dict:
    """Baseline: the player's counted tendencies, no cards."""
    if to_call == 0:
        pb = (0.5 * stats["pfr"]) if street == 0 else 0.7 * stats["agg"] * 0.6
        return {"c": 1 - pb, "r": pb}
    if street == 0:
        pr, play = stats["pfr"], max(stats["pfr"], stats["vpip"])
    else:
        play = 1 - stats["fold_to_bet"]
        pr = play * 0.25 * stats["agg"]
    return {"f": 1 - play, "c": play - pr, "r": pr}
