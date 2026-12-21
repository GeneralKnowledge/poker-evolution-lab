"""Balanced-sizing candidate: only the size of a first post-flop bet changes; every other action is the reference's."""
from sng.config import PRESETS
from sng.engine import derive, play_tournament
from sng.runner import seating_for
from research.level1_fields import FIELDS
from tournaments.opponents import make


def _play(spec, t=0, r=0, seed=49):
    cfg = PRESETS["standard"]
    lineup = [spec] + FIELDS["weak_mixed"]
    agents = [make(s, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, s in enumerate(lineup)]
    return play_tournament(agents, seating_for(r, 6), cfg, seed, t, r)


def test_first_hands_identical_until_a_bet_size_differs():
    ref, bal = _play("e1b_hu"), _play("e1b_hu_bal")
    for hr, hb in zip(ref["hands"], bal["hands"]):
        if hr["actions"] == hb["actions"]:
            continue
        # the first difference must be a bet by entrant 0 with no bet to call: same kind, different amount
        for ar, ab in zip(hr["actions"], hb["actions"]):
            if ar != ab:
                assert ar[0] >= 1 and ar[2] == ab[2] == "r" and hr["entrants"][ar[1]] == 0, (ar, ab)
                return
    raise AssertionError("no bet size changed in a whole tournament")
