"""Decision sanity checker."""
import random

from poker.environment.actions import Action, CALL, FOLD, RAISE
from poker.environment.game import play_hand
from poker.evaluation.sanity import check
from tournaments.opponents import make
from tournaments.runner import deck_for


class Grab:
    def __init__(self, inner):
        self.inner, self.obs = inner, []

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def act(self, obs):
        self.obs.append(obs)
        return self.inner.act(obs)


def _observations(n=30):
    agents = [Grab(make("mathematical", i)) for i in range(6)]
    for k in range(n):
        play_hand(agents, deck_for(3, k), rng=random.Random(k))
    return [o for a in agents for o in a.obs]


def test_agent_decisions_from_real_hands_have_no_legality_errors():
    agents = [make("mathematical", i) for i in range(6)]
    for o in _observations():
        act = agents[o.seat].act(o)
        assert not [i for i in check(o, act, agents[o.seat].last) if i.check in ("legality", "information", "range")]


def test_illegal_choices_are_flagged():
    obs = _observations(5)
    free = next(o for o in obs if not o.can_fold)
    assert any(i.check == "legality" for i in check(free, Action(FOLD)))
    raisable = next(o for o in obs if o.can_raise and o.min_raise_to < o.my_bet + o.my_stack)
    assert any("below minimum" in i.detail for i in check(raisable, Action(RAISE, raisable.min_raise_to - 1)))
    assert not check(raisable, Action(RAISE, raisable.min_raise_to))


def test_pot_odds_consistency_uses_only_own_estimate():
    facing = next(o for o in _observations() if o.to_call > 0 and o.can_fold)
    price = facing.to_call / (facing.pot + facing.to_call)
    assert any(i.check == "pot_odds" for i in check(facing, Action(FOLD), {"eq": min(1.0, price + 0.3)}))
    assert any(i.check == "pot_odds" for i in check(facing, Action(CALL), {"eq": max(0.0, price - 0.3)}))
    assert not check(facing, Action(CALL), {"eq": min(1.0, price + 0.3)})
