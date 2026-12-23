"""Smoke tests and deterministic fixtures for behavioural regimes, sizing interpretation, stack geometry and
the sizing policies (user requirements 21 Dec 20:49 / 20:54 / 20:58). Passing these proves the parts run and
behave as specified on fixed inputs; it never proves an improvement."""
import hashlib
import json

import pytest

from poker.environment.observations import Event, PublicResult
from poker.reads.regime import RegimeRead, SizingRead
from poker.stack_geometry import band, geometry, set_mine_break_even_win
from research.m5_fields import FIELDS_LUNATIC
from sng.config import PRESETS
from sng.engine import derive, play_tournament
from sng.runner import seating_for
from sng.scenarios import decision_obs
from tournaments.opponents import make

BB = 100


def _res(seat_action, start, shown=None, board=("2c", "7d", "9h", "Js", "3s")):
    """Six players; `seat_action` = (seat, kind, amount) pre-flop for seat 2, others fold."""
    hist = [Event(0, 2, *seat_action, 150, 100)] + [Event(0, s, "f", 0, 150, 100) for s in (3, 4, 5, 0, 1)]
    return PublicResult(payoffs=[0] * 6, board=list(board), shown=shown or [None] * 6, history=hist, n_players=6,
                        bb=BB, players=[f"P{i}" for i in range(6)])


def test_deep_premium_shoves_move_belief_to_premium():
    r = RegimeRead()
    start = [4000] * 6
    for _ in range(4):
        r.update(_res(("r", 4000), start, shown=[None, None, ["As", "Ah"], None, None, None]), start)
    assert r.posterior("P2")["premium"] > 0.6


def _fold(start):
    hist = [Event(0, s, "f", 0, 150, 100) for s in (2, 3, 4, 5, 0, 1)]
    return PublicResult(payoffs=[0] * 6, board=[], shown=[None] * 6, history=hist, n_players=6, bb=BB,
                        players=[f"P{i}" for i in range(6)])


def test_short_stack_shoves_are_not_read_as_tilt():
    """Two shoves in seven hands is ordinary push/fold at 3.5 bb, but uncontrolled at 40 bb."""
    r, deep = RegimeRead(), RegimeRead()
    short, big = [350] * 6, [4000] * 6
    for k in range(7):
        if k in (2, 5):
            r.update(_res(("r", 350), short), short)
            deep.update(_res(("r", 4000), big), big)
        else:
            r.update(_fold(short), short)
            deep.update(_fold(big), big)
    assert r.posterior("P2")["wide"] < 0.15
    assert deep.posterior("P2")["wide"] > 3 * r.posterior("P2")["wide"]


def _sized(seat, frac, hole, board=("2c", "7d", "9h", "Js", "3s")):
    pot = 400
    hist = [Event(1, seat, "r", int(frac * pot), pot, 0), Event(1, 0 if seat else 1, "c", int(frac * pot), pot, 0)]
    shown = [None] * 6
    shown[seat] = hole
    return PublicResult(payoffs=[0] * 6, board=list(board), shown=shown, history=hist, n_players=6, bb=BB,
                        players=[f"P{i}" for i in range(6)])


def test_size_read_informative_only_when_size_tracks_strength():
    honest, mixer = SizingRead(), SizingRead()
    for _ in range(6):
        honest.update(_sized(2, 1.0, ["Js", "9d"]))  # pot-size = two pair
        honest.update(_sized(2, 0.5, ["Ad", "Kh"]))  # half-pot = high card
        mixer.update(_sized(2, 1.25, ["Js", "9d"]))
        mixer.update(_sized(2, 1.25, ["Ad", "Kh"]))
    assert honest.read("P2")["informative"] is True
    assert mixer.read("P2")["informative"] is False


def test_effective_stack_and_big_stack_pressure():
    o = decision_obs([20, 15, 100, 25, 18, 22], 2, ["Kc", "9d"])
    g = geometry(o)
    assert g["chip_leader"] and g["me_band"] == "deep"
    for s, row in g["opponents"].items():
        assert row["eff_bb"] == min(100, row["stack_bb"])
        assert row["their_allin"]["needed"] > row["my_allin"]["needed"]  # calling us costs them more
    assert band(2.5) == "critical" and band(12) == "short"
    assert abs(set_mine_break_even_win(100) - 747.5) < 1


def test_short_shover_jams_pairs_at_short_stack_only():
    a = make("scn:short_shover", 1)
    short = decision_obs([30, 30, 18, 22, 4, 30], 4, ["5s", "5h"])
    deep = decision_obs([30, 30, 18, 22, 40, 30], 4, ["5s", "5h"])
    assert a.act(short).amount == short.max_raise_to
    assert a.act(deep).amount < deep.max_raise_to


SPECS = ["evr", "e1b_hu_mix", "e1b_hu_opp", "scn:tilt_spiral", "scn:premium_jammer,gradual", "scn:switcher3"]


def _digest(spec, seed=60):
    cfg = PRESETS["standard"]
    lineup = [spec] + FIELDS_LUNATIC["lunatic_overbettor"]
    ag = [make(s, derive("sng-agent/1", seed, 0, 0, e) % (2**31)) for e, s in enumerate(lineup)]
    h = play_tournament(ag, seating_for(0, 6), cfg, seed, 0, 0)
    return hashlib.sha256(json.dumps(h, sort_keys=True, default=str).encode()).hexdigest()


@pytest.mark.parametrize("spec", SPECS)
def test_deterministic_fixture(spec):
    assert _digest(spec) == _digest(spec)


def test_scenarios_log_truth_and_fixed_twins_never_change():
    cfg = PRESETS["standard"]
    for spec in ("scn:switcher3", "scn:switcher3,fixed", "scn:tilt_spiral,fixed"):
        lineup = ["e1b_hu"] + FIELDS_LUNATIC["lunatic_overbettor"][:4] + [spec]
        ag = [make(s, derive("sng-agent/1", 61, 0, 0, e) % (2**31)) for e, s in enumerate(lineup)]
        play_tournament(ag, seating_for(0, 6), cfg, 61, 0, 0)
        assert ag[5].truth
        if "fixed" in spec:
            assert ag[5].switch_log == []


# --------------------------------------------------------------- behavioural archetypes (21 Dec 22:16)
def test_ace_believer_calls_a_raise_with_a_weak_ace():
    from poker.agents.archetypes import Archetype
    a = Archetype(3, "ace_believer")
    a.strength["ace_attachment"] = 1.0
    o = decision_obs([30, 30, 30, 30, 30, 30], 5, ["As", "4d"], actions={2: "r3", 3: "f", 4: "f"})
    twin = make("arch:ace_believer,off", 3)
    assert twin.act(o).kind == "f"  # engine folds A4o to an early raise
    assert a.act(o).kind == "c" and a.fired[-1][1] == "ace_attachment"


def test_twin_has_no_traits_and_shift_changes_profile():
    t = make("arch:tilter,off", 1)
    assert all(v == 0 for v in t.strength.values())
    s = make("arch:ace_believer,shift=tilter@2", 1)
    from types import SimpleNamespace
    for _ in range(2):
        s.end_hand(SimpleNamespace(payoffs=[0] * 6, bb=100, players=[f"P{i}" for i in range(6)], history=[],
                                   board=[], shown=[None] * 6, n_players=6))
    assert s.profile == "tilter" and s.switch_log == [(2, "tilter")]


@pytest.mark.parametrize("spec", ["arch:mixed_human", "arch:ace_believer,shift=tilter@20"])
def test_archetype_deterministic_fixture(spec):
    assert _digest(spec) == _digest(spec)


def test_stack_suite_seeding_is_stable_across_interpreter_runs():
    import subprocess
    import sys
    code = "from research.stack_suite import stable_seed; print(stable_seed(70, 'shove_3bb_s4_h0_x1.0', 0, 'KTs', 0.125, 'bubble', 'style:tight'))"
    outs = {subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                           env={**__import__("os").environ, "PYTHONHASHSEED": h}).stdout for h in ("1", "2", "random")}
    assert len(outs) == 1
