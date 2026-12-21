"""P3: small-game CFR. Our game trees and exploitability are checked against known values and OpenSpiel."""
import pytest

from poker.cfr.exploit import expected_value, exploitability, uniform_policy
from poker.cfr.games import Kuhn, Leduc
from poker.cfr.solvers import CFR, ExternalSamplingMCCFR


def test_uniform_exploitability_known_values():
    assert exploitability(Kuhn(), uniform_policy(Kuhn())) == pytest.approx(0.458333333, abs=1e-8)
    assert exploitability(Leduc(), uniform_policy(Leduc())) == pytest.approx(2.373611111, abs=1e-8)


def test_kuhn_cfr_plus_converges_to_value():
    s = CFR(Kuhn(), plus=True)
    for _ in range(2000):
        s.iterate()
    p = s.average_policy()
    assert exploitability(Kuhn(), p) < 1e-3
    assert expected_value(Kuhn(), p) == pytest.approx(-1 / 18, abs=1e-3)


def test_mccfr_improves_on_uniform():
    s = ExternalSamplingMCCFR(Kuhn(), seed=0)
    for _ in range(20000):
        s.iterate()
    assert exploitability(Kuhn(), s.average_policy()) < 0.02


@pytest.mark.parametrize("game", [Kuhn(), Leduc()])
def test_matches_openspiel(game):
    pytest.importorskip("pyspiel")
    from poker.cfr.openspiel_check import openspiel_exploitability
    s = CFR(game, plus=True)
    for _ in range(5):
        s.iterate()
    p = s.average_policy()
    assert exploitability(game, p) == pytest.approx(openspiel_exploitability(game, p), abs=1e-9)
    u = uniform_policy(game)
    assert exploitability(game, u) == pytest.approx(openspiel_exploitability(game, u), abs=1e-9)
