"""Smoke tests for the basic versions of the grand-plan parts (M3-M8, H)."""
import gzip
import json
import random

import pytest

from poker.environment.actions import CALL, FOLD, RAISE, Action
from poker.reads.change import ChangeDetector
from poker.reads.player import PlayerModel
from poker.reads.ranges import WeightedRange, combos
from poker.supervisor import SupervisedAgent, SupervisorStop, legal
from research.human_study import power
from research.level1_fields import FIELDS
from research.m5_fields import FIELDS_M5
from research.m7_fields import FIELDS_M7
from sng.config import PRESETS
from sng.engine import derive, play_tournament
from sng.runner import seating_for
from tournaments.opponents import make

STATS = {"vpip": 0.25, "pfr": 0.18, "agg": 0.45, "fold_to_bet": 0.45}


def _play(lineup, seed=60, t=0, r=0):
    agents = [make(s, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, s in enumerate(lineup)]
    return agents, play_tournament(agents, seating_for(r, 6), PRESETS["standard"], seed, t, r)


def test_change_detector_fires_on_abrupt_change_not_on_noise():
    rng = random.Random(0)
    d = ChangeDetector()
    assert sum(d.add(rng.random() < 0.2) for _ in range(200)) <= 1
    assert any(d.add(rng.random() < 0.8) for _ in range(60))


def test_styles_are_a_distribution():
    s = PlayerModel().styles("nobody")
    assert abs(sum(s.values()) - 1) < 1e-9 and len(s) == 6


def test_weighted_range_moves_mass_to_strong_hands_and_removes_dead_cards():
    r = WeightedRange({"As", "Kd"})
    assert all("As" not in combos()[i][0] and "Kd" not in combos()[i][0] for i in r.w)
    before = r.prob_of(["Ah", "Ac"])
    r.update("r", [], frozenset({"As", "Kd"}), 0, 100, 0, STATS)
    assert r.prob_of(["Ah", "Ac"]) > 3 * before
    assert r.prob_of(["7c", "2d"]) > 0  # floor: never impossible
    assert abs(sum(r.probs().values()) - 1) < 1e-9


def test_ev_agent_plays_and_falls_back():
    agents, h = _play(["ev"] + FIELDS["weak_mixed"])
    c = agents[0].counts
    assert c["ev"] > 0 and c["fallback_thin"] > 0 and sum(h["payout"]) > 0


@pytest.mark.parametrize("field", list(FIELDS_M5))
def test_adversarial_fields_play(field):
    _, h = _play(["e1b_hu"] + FIELDS_M5[field])
    assert h["n_hands"] > 0


def test_humanlike_field_plays():
    _, h = _play(["e1b_hu"] + FIELDS_M7["humanlike"])
    assert h["n_hands"] > 0


def test_stage_equity_changes_add_up_to_the_result(tmp_path):
    from research.stage_report import one
    _, h = _play(["e1b_hu"] + FIELDS["soft"])
    r = one(h)
    total = sum(r[f"d_eq@{k}"] for k in (6, 5, 4, 3, 2))
    assert abs(total - (h["payout"][0] - 1.0)) < 1e-9


class _Bad:
    def __init__(self, mode):
        self.mode = mode

    def new_hand(self, *a):
        pass

    def end_hand(self, *a):
        pass

    def explain(self):
        return {}

    def act(self, obs):
        if self.mode == "crash":
            raise RuntimeError("x")
        return Action(RAISE, obs.max_raise_to + 1)


def test_supervisor_replaces_crashes_and_illegal_actions_and_stops():
    agents, _ = _play(["e1b_hu"] + FIELDS["soft"])
    for mode in ("crash", "illegal"):
        sup = SupervisedAgent(_Bad(mode), time_limit=1.0)
        lineup = [sup] + [make(s, 1) for s in FIELDS["soft"]]
        play_tournament(lineup, seating_for(0, 6), PRESETS["standard"], 61, 0, 0)
        assert sup.counts["crashes" if mode == "crash" else "illegal"] == sup.counts["decisions"] > 0
    sup = SupervisedAgent(make("e1b_hu", 1))
    sup.stop()
    with pytest.raises(SupervisorStop):
        play_tournament([sup] + [make(s, 1) for s in FIELDS["soft"]], seating_for(0, 6), PRESETS["standard"], 61, 0, 0)


def test_power_matches_the_grand_plan_numbers():
    p = power(0.2)
    assert 180 <= p["sngs_needed"] <= 220


class _Slow:
    """Every 5th decision takes longer than the limit; keeps receipts like ReceiptAgent."""

    def __init__(self):
        self.n = 0
        self.receipts = []

    def new_hand(self, *a):
        pass

    def end_hand(self, *a):
        pass

    def explain(self):
        return {}

    def act(self, obs):
        import time
        self.n += 1
        if self.n % 5 == 0:
            time.sleep(0.15)
        a = Action(CALL)
        self.receipts.append({"seq": len(self.receipts), "action": {"kind": a.kind}})
        return a


def test_timeout_never_leaves_an_unresolved_or_duplicated_action():
    from sng.situations import history_decisions
    sup = SupervisedAgent(_Slow(), time_limit=0.05, factory=_Slow, max_retired=10_000)
    h = play_tournament([sup] + [make(s, 2) for s in FIELDS["soft"]], seating_for(0, 6), PRESETS["standard"], 62, 0, 0)
    assert sup.finish()["still_running"] == 0
    mine = [1 for _h, _k, e, _o, _s in history_decisions(h) if e == 0]
    assert sup.counts["timeouts"] > 0
    assert len(mine) == sup.counts["decisions"] == len(sup.played)  # one action per decision, none extra
    assert [p["decision"] for p in sup.played] == list(range(len(sup.played)))
    sup_rec = [r for r in sup.all_receipts() if r.get("superseded_by_supervisor")]
    assert len(sup_rec) == sup.counts["timeouts"]  # every late decision's receipt is marked, not counted as played
    assert sup.counts["retired"] == sup.counts["timeouts"]  # a timed-out instance is never reused


class _Hang:
    """Hangs for ever on its 2nd decision (until the test releases it); counts every call after that."""

    def __init__(self, release):
        self.release, self.n, self.hung, self.after = release, 0, False, 0

    def new_hand(self, *a):
        self.after += self.hung

    def end_hand(self, *a):
        self.after += self.hung

    def explain(self):
        return {}

    def act(self, obs):
        self.after += self.hung
        self.n += 1
        if self.n == 2:
            self.hung = True
            self.release.wait()
        return Action(CALL)


def test_a_permanently_hung_agent_is_retired_and_play_goes_on():
    import threading
    import time
    release = threading.Event()
    hung = _Hang(release)
    sup = SupervisedAgent(hung, time_limit=0.05, factory=lambda: make("e1b_hu", 3))
    t0 = time.time()
    h = play_tournament([sup] + [make(s, 2) for s in FIELDS["soft"]], seating_for(0, 6), PRESETS["standard"], 62, 0, 0)
    assert h is not None and time.time() - t0 < 60
    assert sup.counts["timeouts"] == 1 and sup.counts["retired"] == 1 and sup.counts["replaced"] == 1
    assert hung.after == 0  # the hung instance was never called again
    assert sup.finish(wait_s=0.05)["still_running"] == 1  # finish() does not wait for ever either
    release.set()
    # without a factory: safe actions for the rest of play, and play still finishes
    release2 = threading.Event()
    sup2 = SupervisedAgent(_Hang(release2), time_limit=0.05)
    play_tournament([sup2] + [make(s, 2) for s in FIELDS["soft"]], seating_for(0, 6), PRESETS["standard"], 62, 0, 0)
    assert sup2.counts["safe_while_retired"] == sup2.counts["decisions"] - 2
    release2.set()
