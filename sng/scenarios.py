"""Build real tournament decision points (PokerKit states) for scenario tests and range charts.

`decision_obs` plays the forced bets and the scripted actions of the players before the hero, then
returns the `Obs` the hero would see, with the hero's chosen hole cards and a full tournament context.
"""
from __future__ import annotations

import random

from poker.agents.base import Agent
from poker.environment.actions import CALL, FOLD, RAISE, Action
from poker.environment.game import play_hand
from poker.strategy.cards import DECK


class _Stop(Exception):
    pass


class _Script(Agent):
    def __init__(self, plan: str):
        super().__init__(0)
        self.plan = plan  # 'f' fold, 'c' call, 'a' all in, 'r<x>' raise to x big blinds

    def act(self, obs):
        p = self.plan
        if p == "f":
            return Action(FOLD) if obs.can_fold else Action(CALL)
        if p == "c":
            return Action(CALL)
        if p == "a":
            return Action(RAISE, obs.max_raise_to) if obs.can_raise else Action(CALL)
        return Action(RAISE, int(float(p[1:]) * obs.bb))


class _Hero(Agent):
    def act(self, obs):
        self.obs = obs
        raise _Stop


def decision_obs(stacks_bb: list[float], hero: int, hole: list[str], actions: dict[int, str] | None = None,
                 bb: int = 100, ante_bb: float = 0.0, prizes: list[float] = (3.0, 1.8, 1.2, 0, 0, 0),
                 entrants: int = 6, seed: int = 0):
    """stacks_bb by PokerKit seat (0 = SB, n-1 = button; heads-up 1 = button/SB). `actions` = plans of the
    seats that act before the hero (missing seats fold). Returns the hero's Obs."""
    n = len(stacks_bb)
    actions = actions or {}
    rest = [c for c in DECK if c not in hole]
    random.Random(seed).shuffle(rest)
    deck = []
    for s in range(n):
        deck += list(hole) if s == hero else [rest.pop(), rest.pop()]
    deck += rest
    agents = [_Hero(0) if s == hero else _Script(actions.get(s, "f")) for s in range(n)]
    stacks = [int(round(x * bb)) for x in stacks_bb]
    total = sum(stacks)
    paid = sum(1 for p in prizes if p > 0)
    ctx = {"entrants": entrants, "left": n, "prizes": list(prizes), "paid": paid, "buy_in": 1.0, "level": 0,
           "hand_no": 0, "hands_per_level": 10, "hands_left_in_level": 10, "next_level": [bb, 2 * bb, 0],
           "total_chips": total}
    try:
        play_hand(agents, deck, sb=bb // 2, bb=bb, ante=int(ante_bb * bb), stacks=stacks, tournament=True,
                  context=ctx)
    except _Stop:
        return agents[hero].obs
    raise RuntimeError("the hero never acted (everything was decided before its turn)")


def class_hands() -> list[tuple[str, list[str], int]]:
    """(class name, a representative hand, number of combos) for the 169 starting-hand classes."""
    from poker.strategy.cards import ALL_CLASSES, RANKS
    out = []
    for cls in ALL_CLASSES:
        a, b = cls[0], cls[1]
        if a == b:
            out.append((cls, [a + "s", b + "h"], 6))
        elif cls.endswith("s"):
            out.append((cls, [a + "s", b + "s"], 4))
        else:
            out.append((cls, [a + "s", b + "h"], 12))
    assert len(out) == 169 and RANKS
    return out
