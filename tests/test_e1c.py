from collections import Counter

from poker.agents.e1c import E1CAgent, HUFixAgent, _ICM0HU, seat_name_fixed
from poker.environment.game import play_hand
from tournaments.opponents import make
from tournaments.runner import deck_for, run_match


def test_hu_fix_is_e1a_with_six_players():
    a = run_match(["e1a_hu"] + ["style:tight", "station", "aggressive", "balanced", "random"], 4, 4998, workers=1, chunk=4)
    b = run_match(["mathematical"] + ["style:tight", "station", "aggressive", "balanced", "random"], 4, 4998, workers=1, chunk=4)
    assert a["_blocks"] == b["_blocks"]


def test_e1c_is_e1b_in_six_max_cash():
    lineup = ["style:tight", "station", "aggressive", "balanced", "random"]
    a = run_match(["e1c"] + lineup, 4, 4997, workers=1, chunk=4)
    b = run_match(["e1b:conf,0.4"] + lineup, 4, 4997, workers=1, chunk=4)
    assert a["_blocks"] == b["_blocks"]


def _first_actions(spec, hands=120):
    a, b = make(spec, 1), make(spec, 2)
    log = []
    for ag in (a, b):
        f = ag.act

        def act(obs, f=f):
            r = f(obs)
            if obs.street == 0 and not [e for e in obs.history if e.seat == obs.seat]:
                log.append((obs.seat, r.kind))
            return r
        ag.act = act
    for h in range(hands):
        order, names = ([a, b], ["X", "Y"]) if h % 2 == 0 else ([b, a], ["Y", "X"])
        play_hand(order, deck_for(4996, h), players=names)
    return Counter(log)


def test_hu_button_no_longer_folds_most_hands():
    old, new = _first_actions("mathematical"), _first_actions("e1a_hu")
    fold_old = old[(1, "f")] / sum(v for (s, _), v in old.items() if s == 1)
    fold_new = new[(1, "f")] / sum(v for (s, _), v in new.items() if s == 1)
    assert fold_old > 0.7 and fold_new < 0.4


def test_names_and_specs():
    assert seat_name_fixed(1, 2) == "BTN" and seat_name_fixed(0, 2) == "BB"
    assert seat_name_fixed(1, 6) == "BB"
    assert isinstance(make("e1a_hu", 0), HUFixAgent)
    assert isinstance(make("icm0_hu", 0), _ICM0HU)
    e = make("e1c", 0)
    assert isinstance(e, E1CAgent) and e.delta == 0.4 and e.utility == "icm" and e.q["push_bb"] == 12.0
