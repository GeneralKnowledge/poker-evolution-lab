"""B1: the opponent reader sees only public actions, and the communicating agent stays E1-A where the layer is off."""
import random

from poker.agents.calibrated import OpponentReader
from poker.environment.observations import Event, PublicResult


def _result(kind):
    hist = [Event(1, 2, kind, 100 if kind == "r" else 0, 300, 0), Event(1, 3, "c", 100 if kind == "r" else 0, 400, 100 if kind == "r" else 0)]
    return PublicResult([0] * 6, ["2c", "3d", "4h"], [None] * 6, hist, 6, 100, [f"p{i}" for i in range(6)])


class _Obs:
    def __init__(self):
        self.street, self.seat, self.n_players, self.bb = 1, 3, 6, 100
        self.history = [Event(1, 2, "r", 100, 300, 0)]
        self.players = [f"p{i}" for i in range(6)]


def test_reader_learns_bettor_frequency():
    r_agg, r_pas = OpponentReader(), OpponentReader()
    for _ in range(40):
        r_agg.update(_result("r"))
        r_pas.update(_result("c"))
    qa, na = r_agg.bettor_belief(_Obs())
    qp, npas = r_pas.bettor_belief(_Obs())
    assert na == npas == 40
    assert qa > 0.8 > 0.2 > qp


def test_no_bettor_gives_neutral():
    o = _Obs()
    o.history = []
    assert OpponentReader().bettor_belief(o) == (0.5, 0)
