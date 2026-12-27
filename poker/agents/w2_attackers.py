"""W2 targeted attackers (weakness programme; evaluation opponents only, never trained against).

They complement the adversarial-gate exploiters x1-x3 (poker/agents/exploiters.py) and use only public
information. Base play is BalancedBaseline. Built to stress the node W1/W3 found (the response to post-flop
aggression): a better responder must not simply fold more, or these attackers take it back.

Tournament attackers (added 2026-12-27 for the T1-icm safety baseline, thread "Rebuild the poker bot around
T1-icm"); each plays BalancedBaseline outside its trigger:
shovecall  facing a pre-flop all-in with effective stack <= `depth` bb: calls with the top `width` of hands
           (punishes wide shoving).
reshove    facing exactly one pre-flop raise that is not all in, effective stack <= `depth` bb: re-shoves the top
           `width` (punishes opening without a plan against a re-shove).
hupush     heads-up, effective stack <= `depth` bb: first in shoves any two; facing a raise shoves the top `width`
           (punishes tight heads-up calling).
bubble     on the bubble (players left = paid + 1), first in, effective stack <= `depth` bb: shoves the top
           `width` (punishes bubble over-folding).

barrel   Heads-up post-flop: bets `size` x pot when checked to or first to act on the flop with any hand; keeps
         betting the turn (prob `turn`) and river (prob `river`) after betting the previous street, any hand.
         Facing a lead (a bet into it, not a raise of its own bet): raises to pot with prob `raise_lead`, any
         hand. Raised after betting: continues only with equity >= `cont_eq` vs one random hand.
"""
from __future__ import annotations

from ..environment.actions import CALL, FOLD, RAISE, Action
from ..strategy import bet_sizing as bs
from ..strategy.equity import equity
from .opponents import BalancedBaseline


class Barreler(BalancedBaseline):
    name = "w2barrel"

    def __init__(self, seed: int = 0, size: float = 0.75, turn: float = 0.8, river: float = 0.7,
                 raise_lead: float = 0.5, cont_eq: float = 0.60):
        super().__init__(seed)
        self.size, self.turn, self.river, self.raise_lead, self.cont_eq = size, turn, river, raise_lead, cont_eq

    def _bet_prev_street(self, obs) -> bool:
        return any(e.street == obs.street - 1 and e.seat == obs.seat and e.kind == RAISE for e in obs.history)

    def act(self, obs):
        if obs.street == 0 or obs.n_active != 2:
            return super().act(obs)
        mine = [e for e in obs.history if e.street == obs.street and e.seat == obs.seat and e.kind == RAISE]
        if obs.to_call == 0:
            p = 1.0 if obs.street == 1 else (self.turn if obs.street == 2 else self.river)
            if obs.street > 1 and not self._bet_prev_street(obs):
                return super().act(obs)
            if obs.can_raise and self.rng.random() < p:
                return bs.bet(obs, self.size)
            return Action(CALL)
        if mine:  # we bet and were raised
            eq = equity(obs.hole, obs.board, 1, 100, self.rng)
            return Action(CALL) if eq >= self.cont_eq else Action(FOLD)
        if obs.can_raise and self.rng.random() < self.raise_lead:
            return Action(RAISE, bs.raise_to(obs, 1.0))
        return super().act(obs)


def _eff_bb(obs) -> float:
    me = obs.my_stack + obs.my_bet
    others = [obs.stacks[i] + obs.bets[i] for i in range(obs.n_players) if i != obs.seat and obs.active[i]]
    return min(me, max(others or [0])) / obs.bb


def _shove(obs):
    return Action(RAISE, obs.max_raise_to) if obs.can_raise else Action(CALL)


def _pre_raises(obs):
    return [e for e in obs.history if e.street == 0 and e.kind == RAISE and e.seat != obs.seat]


def _pre_voluntary(obs):
    return [e for e in obs.history if e.street == 0 and e.kind in (RAISE, CALL) and e.seat != obs.seat]


class ShoveCaller(BalancedBaseline):
    name = "w2shovecall"

    def __init__(self, seed: int = 0, width: float = 0.35, depth: float = 20):
        super().__init__(seed)
        self.width, self.depth = width, depth

    def act(self, obs):
        r = _pre_raises(obs)
        if obs.street == 0 and r and obs.stacks[r[-1].seat] == 0 and _eff_bb(obs) <= self.depth:
            from ..strategy.equity import preflop_rank
            return Action(CALL) if preflop_rank(obs.hole) >= 1 - self.width else Action(FOLD)
        return super().act(obs)


class ReShover(BalancedBaseline):
    name = "w2reshove"

    def __init__(self, seed: int = 0, width: float = 0.40, depth: float = 25):
        super().__init__(seed)
        self.width, self.depth = width, depth

    def act(self, obs):
        r = _pre_raises(obs)
        if obs.street == 0 and len(r) == 1 and obs.stacks[r[0].seat] > 0 and _eff_bb(obs) <= self.depth:
            from ..strategy.equity import preflop_rank
            return _shove(obs) if preflop_rank(obs.hole) >= 1 - self.width else Action(FOLD)
        return super().act(obs)


class HUPusher(BalancedBaseline):
    name = "w2hupush"

    def __init__(self, seed: int = 0, width: float = 0.60, depth: float = 15):
        super().__init__(seed)
        self.width, self.depth = width, depth

    def act(self, obs):
        hu = obs.tournament and obs.tournament["left"] == 2
        if hu and obs.street == 0 and _eff_bb(obs) <= self.depth:
            from ..strategy.equity import preflop_rank
            r = _pre_raises(obs)
            if not r:
                return _shove(obs)
            if obs.stacks[r[-1].seat] > 0:
                return _shove(obs) if preflop_rank(obs.hole) >= 1 - self.width else Action(FOLD)
        return super().act(obs)


class BubbleShover(BalancedBaseline):
    name = "w2bubble"

    def __init__(self, seed: int = 0, width: float = 0.50, depth: float = 20):
        super().__init__(seed)
        self.width, self.depth = width, depth

    def act(self, obs):
        t = obs.tournament
        if t and t["left"] == t["paid"] + 1 and obs.street == 0 and not _pre_voluntary(obs) \
                and _eff_bb(obs) <= self.depth:
            from ..strategy.equity import preflop_rank
            return _shove(obs) if preflop_rank(obs.hole) >= 1 - self.width else super().act(obs)
        return super().act(obs)


ATTACKERS = {"barrel": Barreler, "shovecall": ShoveCaller, "reshove": ReShover, "hupush": HUPusher,
             "bubble": BubbleShover}
