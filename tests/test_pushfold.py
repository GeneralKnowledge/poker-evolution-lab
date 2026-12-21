"""Heads-up push/fold CFR+ (poker/cfr/pushfold.py) checked against Miltersen & Soerensen (2007),
"A near-optimal strategy for a heads-up no-limit Texas Hold'em poker tournament" (blinds 300/600):
the hand the small blind mixes at each effective stack (their Figure 5 / Theorem 1) and the 43s / J2
reversal between 1,800 and 3,600 chips (their Figure 7)."""
import os

import numpy as np
import pytest

from poker.cfr.pushfold import CLASSES, INDEX, PushFold, equity_matrix, weights

CACHE = os.path.join(os.path.dirname(__file__), "..", "results", "cfr", "pushfold_equity_5000.json")


@pytest.fixture(scope="module")
def game():
    return weights(), equity_matrix(5000, cache=CACHE)


def test_weights_count_every_deal(game):
    W, _ = game
    assert W.sum() == 1326 * 1225 and W[INDEX["AA"], INDEX["AA"]] == 6


@pytest.mark.parametrize("chips,hand", [(1800, "T2o"), (2100, "95o"), (2200, "92s"), (2600, "43s"),
                                        (3000, "96o"), (4000, "86o")])
def test_published_mixed_hand_is_marginal(game, chips, hand):
    W, E = game
    g = PushFold(chips / 600, E, W)
    p, q, curve = g.solve(2000)
    assert curve[-1][1] < 1e-5
    gap = np.abs(g.button_values(q) - g.fold)
    assert list(np.argsort(gap)).index(INDEX[hand]) < 2  # the paper's mixed hand is (one of) the two closest


@pytest.mark.parametrize("bb,hand,jam", [(3, "43s", False), (3, "J2o", True), (6, "43s", True), (6, "J2o", False)])
def test_43s_j2_reversal(game, bb, hand, jam):
    W, E = game
    p, _, _ = PushFold(bb, E, W).solve(2000)
    assert (p[INDEX[hand]] > 0.5) == jam
