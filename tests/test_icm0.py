"""SNG-ICM0: tournament context in Obs, ICM utility, push/fold, bubble calls, short stacks, heads-up."""
import random

from poker.agents.icm0 import ICM0Agent
from poker.agents.mathematical import MathematicalAgent
from poker.agents.opponents import CallingStation, AggressiveAgent
from poker.environment.game import play_hand
from sng.config import PRESETS
from sng.engine import play_tournament, sng_deck
from sng.replay import check_history
from sng.runner import seating_for
from sng.scenarios import class_hands, decision_obs
from tournaments.runner import deck_for

TOP3 = (3.0, 1.8, 1.2, 0, 0, 0)
HANDS = class_hands()[::4]  # 43 classes spread over the strength order


def share(util, stacks, hero, actions=None, prizes=TOP3):
    ag = ICM0Agent(1, utility=util, samples=120)
    act = tot = 0
    for _, h, c in HANDS:
        o = decision_obs(stacks, hero, h, actions=actions, prizes=prizes)
        tot += c
        act += c * (ag.act(o).kind in ("r", "c"))
    return act / tot


def test_cash_game_play_is_exactly_e1a():
    for k in range(20):
        a = [ICM0Agent(i) for i in range(3)] + [CallingStation(3), AggressiveAgent(4), CallingStation(5)]
        b = [MathematicalAgent(i) for i in range(3)] + [CallingStation(3), AggressiveAgent(4), CallingStation(5)]
        ra = play_hand(a, deck_for(3001, k), rng=random.Random(k))
        rb = play_hand(b, deck_for(3001, k), rng=random.Random(k))
        assert ra.payoffs == rb.payoffs and ra.history == rb.history


def test_tournament_context_reaches_agents():
    o = decision_obs([10] * 6, 5, ["As", "Kh"])
    t = o.tournament
    assert t["entrants"] == 6 and t["left"] == 6 and t["prizes"][:3] == [3.0, 1.8, 1.2]
    seen = []

    class Spy(ICM0Agent):
        def act(self, obs):
            seen.append(obs.tournament)
            return super().act(obs)

    h = play_tournament([Spy(i) for i in range(6)], seating_for(0, 6), PRESETS["standard"], 35, 0, 0)
    assert check_history(h) == []
    assert all(t is not None and 2 <= t["left"] <= 6 and t["total_chips"] == 9000 for t in seen)


def test_utility_busted_heads_up_still_gets_second_prize():
    o = decision_obs([25, 5], 1, ["As", "Kh"], prizes=(3.0, 1.8, 0, 0, 0, 0))
    ag = ICM0Agent(1)
    assert ag.utility_of(o, [3000, 0]) == 1.8 and abs(ag.utility_of(o, [0, 3000]) - 3.0) < 1e-9


def test_push_fold_wider_when_later_and_shorter():
    chips = {pos: share("chips", [bb] * 6, seat) for pos, seat in (("UTG", 2), ("BTN", 5)) for bb in (10,)}
    assert chips["UTG"] < chips["BTN"]
    assert share("chips", [3] * 6, 5) > share("chips", [10] * 6, 5)
    assert share("icm", [3] * 6, 5) > share("icm", [10] * 6, 5)


def test_icm_pushes_tighter_than_chips_with_three_paid():
    assert share("icm", [10] * 6, 5) < share("chips", [10] * 6, 5)


def test_bubble_medium_stack_calls_the_chip_leader_much_tighter_than_chip_ev():
    icm = share("icm", [40, 20, 10, 10], 1, actions={0: "a"})
    chips = share("chips", [40, 20, 10, 10], 1, actions={0: "a"})
    assert icm < 0.5 * chips
    # the chip leader can call a short stack far more freely than the medium stack can call the leader
    assert share("icm", [5, 40, 20, 15], 1, actions={0: "a"}) > icm + 0.3


def test_bubble_eq_needed_above_chip_price():
    o = decision_obs([40, 20, 10, 10], 1, ["Ts", "Th"], actions={0: "a"})
    a, b = ICM0Agent(1, "icm"), ICM0Agent(1, "chips")
    a.act(o)
    b.act(o)
    assert a.last["eq_needed"] > b.last["eq_needed"] + 0.1


def test_short_stack_does_not_blind_away():
    for left in (4, 6):
        assert share("icm", [1.5] + [25] * (left - 1), 0) > 0.85


def test_heads_up_icm_and_chips_agree():
    hu = (3.0, 1.8, 0, 0, 0, 0)
    for stacks, hero, acts in (([25, 5], 1, None), ([20, 10], 1, None), ([5, 25], 0, {1: "a"})):
        ag_i, ag_c = ICM0Agent(7, "icm"), ICM0Agent(7, "chips")
        diff = 0
        for _, h, c in HANDS:
            o = decision_obs(stacks, hero, h, actions=acts, prizes=hu)
            diff += ag_i.act(o).kind != ag_c.act(o).kind
        assert diff <= 1  # identical up to a float near-tie


def test_icm0_tournaments_replay():
    for t in range(2):
        ags = [ICM0Agent(10 + i) if i % 2 == 0 else ICM0Agent(10 + i, "chips") for i in range(6)]
        h = play_tournament(ags, seating_for(t, 6), PRESETS["standard"], 35, t, t)
        assert check_history(h) == []


def test_e1a_sng_baseline_digests_unchanged_by_context():
    """Adding tournament context to Obs must not change the frozen baselines: block 0 of the committed E1-A
    run (results/sng/baselines.json, seed 31) is replayed and must give the same tournament digests."""
    import json
    from pathlib import Path
    from sng.runner import _block
    base = json.loads((Path(__file__).parent.parent / "results/sng/baselines.json").read_text())
    run = base["families"]["e1_table"]["runs"]["E1-A"]
    _, out, _, _, _ = _block((run["lineup"], 31, 0, run["config"], False, False))
    assert [s["digest"] for s in out] == run["digests"][0]
