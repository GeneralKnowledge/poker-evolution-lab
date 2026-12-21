"""Level 1 step 2A: the situation object (poker/situation.py).

Covers the 2A gate's code-level requirements: conventions (bands, positions, action order, effective stacks),
agreement with PokerKit on every decision of real tournaments, reconstruction of every decision from a stored
history, fault detection with a legal fallback or controlled stop, no hidden information, and that the
reference agent plays identically when it reads the situation object.
"""
import dataclasses
import json

import pytest

import poker.environment.game as game
from poker.environment.observations import Event
from poker.situation import BANDS, SituationError, action_order, as_record, band, build, seat_name, verify
from sng.config import PRESETS
from sng.engine import play_tournament
from sng.situations import history_decisions
from tournaments.opponents import make

CFG = PRESETS["standard"]
FIELD = ["weak:station", "weak:lag", "weak:fitfold", "weak:beginner", "weak:passive"]


class Recorder:
    """Wraps an agent and keeps every observation it was given."""

    def __init__(self, inner):
        self.inner, self.seen = inner, []

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def new_hand(self, seat, n):
        self.inner.new_hand(seat, n)

    def end_hand(self, result):
        self.inner.end_hand(result)

    def act(self, obs):
        self.seen.append(obs)
        return self.inner.act(obs)


def _tournament(spec="e1b_hu", seed=4321, t=0, wrap=False):
    agents = [make(s, 1000 + e) for e, s in enumerate([spec] + FIELD)]
    if wrap:
        agents = [Recorder(a) for a in agents]
    hist = play_tournament(agents, list(range(6)), CFG, seed, t, 0)
    return hist, agents


# ---------------------------------------------------------------- conventions
def test_bands_do_not_overlap():
    assert band(0) == "0-5" and band(4.999) == "0-5" and band(5) == "5-10" and band(9.99) == "5-10"
    assert band(15) == "15-25" and band(25) == "25-40" and band(60) == "60+" and band(500) == "60+"
    assert len(set(BANDS)) == 7


def test_positions_and_order():
    assert [seat_name(s, 6) for s in range(6)] == ["SB", "BB", "UTG", "HJ", "CO", "BTN"]
    assert seat_name(1, 2) == "BTN" and seat_name(0, 2) == "BB"
    assert action_order(2, 0) == (1, 0) and action_order(2, 2) == (0, 1)
    assert action_order(6, 0) == (2, 3, 4, 5, 0, 1) and action_order(6, 1) == (0, 1, 2, 3, 4, 5)
    assert [seat_name(s, 4) for s in range(4)] == ["SB", "BB", "CO", "BTN"]


def test_effective_stacks_per_opponent():
    hist, agents = _tournament(wrap=True)
    n = 0
    for obs in (o for a in agents for o in a.seen):
        s = build(obs)
        for o in s.opponents:
            assert o.eff == min(obs.stacks[obs.seat], obs.stacks[o.seat])
            assert o.band == band(o.eff / obs.bb)
        holding = [o.eff for o in s.opponents if o.in_hand]
        assert s.eff_largest == max(holding) and s.eff_smallest == min(holding)
        assert s.multiway == (len(holding) > 1)
        n += 1
    assert n > 20


# ---------------------------------------------------------------- PokerKit agreement, every decision
def test_every_decision_agrees_with_pokerkit(monkeypatch):
    monkeypatch.setattr(game, "CHECK_SITUATION", True)
    for t in range(3):
        _tournament(seed=4322, t=t)  # raises SituationError on any disagreement


def test_cash_decisions_agree_with_pokerkit(monkeypatch):
    from tournaments.runner import run_match
    monkeypatch.setattr(game, "CHECK_SITUATION", True)
    run_match(["e1b_hu", "station", "tight", "aggressive", "balanced", "random"], 4, 4998, workers=1, chunk=4)


# ---------------------------------------------------------------- reconstruction from the stored history
def test_replayed_observations_equal_what_the_agents_saw():
    hist, agents = _tournament(seed=4323, wrap=True)
    seen = {}
    for e, a in enumerate(agents):
        for obs in a.seen:
            seen.setdefault(e, []).append(obs)
    replayed = {}
    for _h, _k, e, obs, sit in history_decisions(json.loads(json.dumps(hist))):
        replayed.setdefault(e, []).append(obs)
        assert sit == build(obs)
    assert {e: len(v) for e, v in replayed.items()} == {e: len(v) for e, v in seen.items()}
    for e in seen:
        for a, b in zip(seen[e], replayed[e]):
            assert dataclasses.asdict(a) == dataclasses.asdict(b)


# ---------------------------------------------------------------- faults: detected, never guessed
def _one_obs(street=1):
    _, agents = _tournament(seed=4324, wrap=True)
    return next(o for o in agents[0].seen if o.street == street and o.to_call > 0 and len(o.history) > 2)


@pytest.mark.parametrize("kind,mutate", [
    ("actor", lambda o: o.active.__setitem__(o.seat, False)),
    ("accounting", lambda o: setattr(o, "pot", o.pot - 1)),
    ("accounting", lambda o: setattr(o, "to_call", o.to_call + 7)),
    ("allin", lambda o: (o.stacks.__setitem__(o.seat, 0), setattr(o, "my_stack", 0))),
    ("history", lambda o: o.history.append(Event(o.street, next(s for s in range(o.n_players)
                                                                  if s != o.seat and o.active[s]), "f", 0, 0, 0))),
    ("observation", lambda o: setattr(o, "board", o.board[:-1] + ["Zz"])),
    ("observation", lambda o: setattr(o, "hole", [o.hole[0], o.hole[0]])),
    ("actor", lambda o: setattr(o, "button", 0)),
])
def test_faults_are_detected(kind, mutate):
    obs = _one_obs()
    build(obs)  # the untouched observation is fine
    mutate(obs)
    with pytest.raises(SituationError) as e:
        build(obs)
    assert e.value.kind == kind


def test_pokerkit_disagreement_is_detected():
    class Fake:
        pass
    obs = _one_obs()
    sit = build(obs)
    st = Fake()
    st.actor_index, st.street_index, st.total_pot_amount = sit.seat, sit.street, sit.pot + 20
    st.checking_or_calling_amount, st.stacks, st.bets = sit.to_call, list(obs.stacks), list(obs.bets)
    st.statuses = list(obs.active)
    st.can_complete_bet_or_raise_to = lambda: sit.can_raise
    st.min_completion_betting_or_raising_to_amount = sit.min_raise_to
    st.max_completion_betting_or_raising_to_amount = sit.max_raise_to
    with pytest.raises(SituationError, match="pot"):
        verify(sit, st)


def test_fallback_is_legal_and_stop_is_controlled():
    from poker.agents.situated import SituatedE1BHUAgent
    obs = _one_obs()
    obs.pot -= 1
    a = SituatedE1BHUAgent(1)
    act = a.act(obs)
    assert act.kind == "f" and obs.can_fold  # facing a bet: fold is always legal
    assert a.last["why"] == "situation_error" and a.errors[0][0] == "accounting"
    obs.to_call = 0  # checking free -> check, never fold
    obs.can_fold = False
    assert SituatedE1BHUAgent(1).act(obs).kind == "c"
    with pytest.raises(SituationError):
        SituatedE1BHUAgent(1, on_error="stop").act(obs)


# ---------------------------------------------------------------- no hidden information
def test_situation_holds_only_own_cards():
    import re
    _, agents = _tournament(seed=4325, wrap=True)
    card = re.compile(r'"([2-9TJQKA][cdhs])"')
    n = 0
    for a in agents:
        for obs in a.seen:
            found = set(card.findall(json.dumps(as_record(build(obs)))))
            assert found <= set(obs.hole) | set(obs.board)
            n += 1
    assert n > 50


# ---------------------------------------------------------------- reference plays identically
def test_situated_reference_plays_identically():
    a, _ = _tournament("e1b_hu", seed=4326)
    b, agents = _tournament("e1b_hu_sit", seed=4326)
    strip = lambda h: [x for x in h["hands"]]  # noqa: E731
    assert strip(a) == strip(b) and a["finish"] == b["finish"]
    assert agents[0].errors == []


# ---------------------------------------------------------------- tournament lifecycle (6 -> 2 players)
def test_lifecycle_transitions_and_positions(monkeypatch):
    """Every table size from six to heads-up, blind/button rotation over live seats, and a hand with two or
    more eliminations, all with the situation checked against PokerKit at every decision."""
    monkeypatch.setattr(game, "CHECK_SITUATION", True)
    sizes, multi_bust = set(), 0
    for t in range(12):
        hist, _ = _tournament(seed=4330, t=t)
        hands = hist["hands"]
        for a, b in zip(hands, hands[1:]):
            n = len(a["seats"])
            sizes.add(n)
            # the button (PokerKit index n-1) of the next hand is the next live physical seat after this button
            btn, live_next = a["seats"][-1], set(b["seats"])
            assert b["seats"][-1] == next(s for s in ((btn + k) % 6 for k in range(1, 7)) if s in live_next)
            if len(b["seats"]) <= n - 2:
                multi_bust += 1
        sizes.add(len(hands[-1]["seats"]))
        for _h, _k, _e, obs, sit in history_decisions(json.loads(json.dumps(hist))):
            names = [seat_name(s, sit.n) for s in range(sit.n)]
            assert len(set(names)) == sit.n
            if sit.n == 2:
                assert sit.position == ("BTN" if sit.seat == 1 else "BB") and sit.order[0] == (1 if sit.street == 0 else 0)
            else:
                assert names[0] == "SB" and names[1] == "BB" and names[-1] == "BTN"
    assert sizes >= {6, 5, 4, 3, 2}
    assert multi_bust >= 1


# ---------------------------------------------------------------- named transition states (user, 21 Dec 16:09, 18:04)
def _first_decisions(seed, tournaments):
    """For every hand, the first decision's situation, with the hand record and the previous hand's size."""
    for t in range(tournaments):
        hist, _ = _tournament(seed=seed, t=t)
        hist = json.loads(json.dumps(hist))
        first = {}
        for h, _k, _e, obs, sit in history_decisions(hist):
            first.setdefault(h, (obs, sit))
        prev_n = 6
        for h, hd in enumerate(hist["hands"]):
            if h in first:
                yield t, hd, prev_n, *first[h]
            prev_n = len(hd["seats"])


def test_transition_states_six_to_heads_up():
    """At the first decision after every elimination (6->5, 5->4, the bubble, three-handed, heads-up, and hands
    with two or more eliminations): table size, players left, stage, payout pressure, who is still seated and
    per-opponent effective stacks with unequal stacks all follow from the stored state, not from labels."""
    seen = {}
    for t, hd, prev_n, obs, sit in _first_decisions(seed=4330, tournaments=12):
        n = len(hd["seats"])
        assert sit.n == n and sit.left == n and len(sit.opponents) == n - 1
        assert sit.paid == 3 and len(sit.prizes) >= 1
        expect = {2: "heads_up", 3: "itm", 4: "bubble"}.get(n)
        if expect:
            assert sit.stage == expect
        else:
            assert sit.stage in ("early", "middle")
        # only entrants still seated appear, under the hand's own names
        assert {o.name for o in sit.opponents} | {obs.players[sit.seat]} == set(obs.players)
        assert len(set(obs.players)) == n
        # effective stack is per opponent: min(own stack, that opponent's stack), never a table average
        for o in sit.opponents:
            assert o.eff == min(sit.my_stack, o.stack)
        if n < prev_n:
            kind = f"{prev_n}->{n}" if prev_n - n == 1 else "multi"
            seen[kind] = seen.get(kind, 0) + 1
            if n == 2:
                assert sit.position in ("BTN", "BB")
    for kind in ("6->5", "5->4", "4->3", "3->2", "multi"):
        assert seen.get(kind, 0) >= 1, (kind, seen)


def test_blind_rise_is_separate_from_stack_change():
    """Across a level change the stack in big blinds falls although no chips moved: the situation keeps the
    chip stack, the current big blind and the next level's big blind apart, so a stack change from decisions
    can be told from one caused by rising blinds."""
    rises = 0
    for t, hd, prev_n, obs, sit in _first_decisions(seed=4341, tournaments=6):
        assert sit.my_stack_bb == pytest.approx(sit.my_stack / sit.bb)
        if sit.next_bb > sit.bb:
            assert sit.my_stack_next_bb == pytest.approx(sit.my_stack / sit.next_bb)
            assert sit.my_stack_next_bb < sit.my_stack_bb
            rises += 1
    assert rises >= 1
