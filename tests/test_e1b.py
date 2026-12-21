from tournaments.opponents import make
from tournaments.runner import run_match


def test_e1b_zero_delta_is_e1a():
    a = run_match(["e1b:conf,0"] + ["tight", "station", "aggressive", "balanced", "random"], 4, 4999, workers=1, chunk=4)
    b = run_match(["mathematical"] + ["tight", "station", "aggressive", "balanced", "random"], 4, 4999, workers=1, chunk=4)
    assert a["_blocks"] == b["_blocks"]


def test_e1b_spec():
    ag = make("e1b:uniform,0.2", 1)
    assert ag.mode == "uniform" and ag.delta == 0.2
