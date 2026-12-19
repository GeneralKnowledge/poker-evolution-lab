"""Policy divergence (PC metric): the whole action distribution must survive compression, not just the
top action. Compares a candidate's probabilities against the reference's on the same decisions.

The metric itself lives in compression-core (`compression_core.validation.divergence`); this module
only supplies poker's action groups (raises, all-in) and names the weak-hand focus "bluff"."""
from __future__ import annotations

import numpy as np

from compression_core.validation import divergence

# Action indices from poker.agents.neural.ACTIONS
FOLD, CALL, BET_HALF, BET_POT, BET_2POT, ALL_IN = range(6)
RAISES = [BET_HALF, BET_POT, BET_2POT, ALL_IN]


def compare(p_ref: np.ndarray, p_new: np.ndarray, strata: dict[str, np.ndarray] | None = None,
            weak_hand: np.ndarray | None = None) -> dict:
    """p_ref, p_new: (N, 6) masked probabilities. strata: name -> bool mask over N.
    weak_hand: bool mask of decisions where a raise is a bluff (for bluff-frequency preservation)."""
    return divergence(p_ref, p_new, strata, groups={"raise": RAISES, "allin": [ALL_IN]},
                      focus=weak_hand, focus_name="bluff")
