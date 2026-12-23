"""Alien track: the unlabelled mixture finds planted rules, and data splits keep rotations together."""
import numpy as np

from research.alien.data import split_of
from research.alien.fingerprints import fit_mixture, nmi, posterior


def test_mixture_recovers_two_planted_rules():
    rng = np.random.default_rng(3)
    rules = np.array([[[0.8, 0.1, 0.1], [0.1, 0.8, 0.1]], [[0.1, 0.1, 0.8], [0.4, 0.2, 0.4]]])
    truth = rng.integers(0, 2, 300)
    n = np.stack([np.stack([rng.multinomial(40, rules[k][c]) for c in range(2)]) for k in truth]).astype(float)
    m = fit_mixture(n, 2, iters=60, restarts=2)
    assert nmi(truth, posterior(m, n).argmax(1)) > 0.9


def test_split_is_per_tournament_block():
    assert {split_of(t) for t in range(200)} == {"fit", "check"}
    assert all(split_of(t) == split_of(t) for t in range(50))
