"""Regression pin for the frozen push/fold control (user, 21 December 18:04): every future solver change must
still solve the ORIGINAL game to the same answer. Values recorded 21 December 2026 from poker/cfr/pushfold.py
(CFR+, 2000 iterations, equity cache results/cfr/pushfold_equity_5000.json). The staged tree
(poker/cfr/hu_preflop.py, stage "pushfold") must reproduce them too.

Columns: effective stack (bb), game value for the button (bb), button jam share, big blind call share."""
import os

import pytest

from poker.cfr.hu_preflop import HUPreflop
from poker.cfr.pushfold import PushFold, equity_matrix, range_share, weights

CACHE = os.path.join(os.path.dirname(__file__), "..", "results", "cfr", "pushfold_equity_5000.json")
PINNED = [(3, 0.05161, 0.7804, 0.9186), (5, 0.05612, 0.7181, 0.6159), (8, -0.00447, 0.6213, 0.4505),
          (10, -0.04552, 0.5840, 0.3749), (15, -0.12715, 0.4557, 0.2820), (20, -0.18290, 0.4040, 0.2198)]


@pytest.fixture(scope="module")
def game():
    return weights(), equity_matrix(5000, cache=CACHE)


@pytest.mark.parametrize("S,value,jam,call", PINNED)
def test_pushfold_control_is_unchanged(game, S, value, jam, call):
    W, E = game
    g = PushFold(S, E, W)
    p, q, curve = g.solve(2000)
    assert curve[-1][1] < 1e-5  # exploitability within the push/fold game
    assert g.value(p, q) == pytest.approx(value, abs=2e-4)
    assert range_share(p, W) == pytest.approx(jam, abs=0.005)
    assert range_share(q, W) == pytest.approx(call, abs=0.005)


@pytest.mark.parametrize("S,value,jam,call", PINNED[2:4])
def test_staged_tree_reproduces_the_control(game, S, value, jam, call):
    W, E = game
    h = HUPreflop("pushfold", S, E, W)
    h.solve(1000)
    assert h.exploitability() < 1e-4
    assert h.value() == pytest.approx(value, abs=5e-4)
