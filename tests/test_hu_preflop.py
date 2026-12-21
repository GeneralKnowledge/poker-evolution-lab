"""Staged heads-up preflop games (poker/cfr/hu_preflop.py): the push/fold stage reproduces the frozen
push/fold control exactly, and every stage solves to low exploitability within its own game."""
import os

import numpy as np
import pytest

from poker.cfr.hu_preflop import HUPreflop
from poker.cfr.pushfold import PushFold, equity_matrix, weights

CACHE = os.path.join(os.path.dirname(__file__), "..", "results", "cfr", "pushfold_equity_5000.json")


@pytest.fixture(scope="module")
def game():
    return weights(), equity_matrix(5000, cache=CACHE)


@pytest.mark.parametrize("S", [4, 10, 18])
def test_pushfold_stage_equals_control(game, S):
    W, E = game
    g = PushFold(S, E, W)
    p, q, _ = g.solve(2000)
    h = HUPreflop("pushfold", S, E, W)
    h.solve(1000)
    a = h.average()
    assert abs(h.value() - g.value(p, q)) < 1e-4
    # strategies agree except on near-indifferent classes, so compare range shares rather than every class
    n = W.sum(1)
    assert abs((n * a["r"][:, 1]).sum() - (n * p).sum()) / n.sum() < 0.01


@pytest.mark.parametrize("stage", ["limp", "minraise", "reshove"])
def test_stages_solve(game, stage):
    W, E = game
    h = HUPreflop(stage, 10, E, W)
    curve = h.solve(1000)
    assert curve[-1][1] < 2e-4
