"""Fullhouse Bot (advitrocks9/fullhouse-bot, MIT, Deep CFR, shipped v17 weights) as an agent in our harness. F0.

The bot's own runtime (`bot/bot.py`: feature encoder, NumPy inference, <= 12 bb push/fold chart) is called
unchanged with the engine-format state dict it was built for. The dict is built only from our `Obs` (own hole
cards + public information), so no hidden information can reach it. Chip units match (50/100 blinds,
10,000 stacks). Their code is not vendored: set FULLHOUSE_DIR to a checkout (default /home/user/ext3/fh,
head e504793).
"""
from __future__ import annotations

import importlib
import os
import sys

from ..environment.actions import CALL, FOLD, RAISE, Action
from .base import Agent

STREETS = ("preflop", "flop", "turn", "river")
_MOD = None


def _bot():
    global _MOD
    if _MOD is None:
        d = os.environ.get("FULLHOUSE_DIR", "/home/user/ext3/fh")
        if d not in sys.path:
            sys.path.insert(0, d)
        _MOD = importlib.import_module("bot.bot")
    return _MOD


def engine_state(obs) -> dict:
    """The Fullhouse engine's action_request dict, from public information and our own cards only."""
    n = obs.n_players
    sb, bb = (obs.button + 1) % n, (obs.button + 2) % n
    log = [{"seat": sb, "action": "small_blind", "amount": obs.bb // 2},
           {"seat": bb, "action": "big_blind", "amount": obs.bb}]
    street_bet = {}
    cur_street = 0
    for e in obs.history:
        if e.street != cur_street:
            cur_street, street_bet = e.street, {}
        if e.kind == "f":
            log.append({"seat": e.seat, "action": "fold", "amount": 0})
        elif e.kind == "r":
            log.append({"seat": e.seat, "action": "raise", "amount": int(e.amount)})
        elif e.to_call > 0:
            log.append({"seat": e.seat, "action": "call", "amount": int(e.amount)})
        else:
            log.append({"seat": e.seat, "action": "check", "amount": 0})
    folded = {e.seat for e in obs.history if e.kind == "f"}
    players = [{"seat": i, "bot_id": obs.players[i], "stack": int(obs.stacks[i]),
                "state": "folded" if i in folded else ("all_in" if obs.stacks[i] == 0 else "active"),
                "is_folded": i in folded, "is_all_in": obs.stacks[i] == 0 and i not in folded,
                "bet_this_street": int(obs.bets[i]), "hole_cards": None} for i in range(n)]
    cur_bet = max(obs.bets)
    min_raise_to = obs.min_raise_to if obs.can_raise else cur_bet + obs.bb
    return {"type": "action_request", "hand_id": "h", "street": STREETS[obs.street], "seat_to_act": obs.seat,
            "pot": int(obs.pot), "community_cards": list(obs.board), "current_bet": int(cur_bet),
            "min_raise_to": int(min_raise_to), "amount_owed": int(obs.to_call), "can_check": obs.to_call == 0,
            "your_cards": list(obs.hole), "your_stack": int(obs.my_stack), "your_bet_this_street": int(obs.my_bet),
            "players": players, "action_log": log}


class FullhouseAgent(Agent):
    name = "fullhouse"
    _fallbacks = 0  # process-wide counters (decide() swallows exceptions and returns a safe default)
    _push = 0

    def __init__(self, seed: int = 0):
        super().__init__(seed)
        self.mod = _bot()
        self.last = {}
        self.stats = {"decisions": 0, "fallbacks": 0, "push_fold": 0}
        if not getattr(self.mod, "_counted", False):  # count the runtime's silent exception fallback
            orig = self.mod._safe_default_action
            pf = self.mod._push_fold

            def safe(state, _o=orig):
                FullhouseAgent._fallbacks += 1
                return _o(state)

            def push(state, _p=pf):
                r = _p(state)
                FullhouseAgent._push += r is not None
                return r
            self.mod._safe_default_action, self.mod._push_fold, self.mod._counted = safe, push, True

    def act(self, obs) -> Action:
        st = engine_state(obs)
        self.mod._RNG = self.rng  # the bot samples its mixed strategy from this; ours is reseeded per hand
        f0 = FullhouseAgent._fallbacks
        a = self.mod.decide(st)
        self.stats["decisions"] += 1
        self.stats["fallbacks"] += FullhouseAgent._fallbacks - f0
        kind = a.get("action")
        self.last = {"engine_action": dict(a)}
        if kind == "fold":
            return Action(FOLD) if obs.to_call > 0 else Action(CALL)
        if kind in ("check", "call"):
            return Action(CALL)
        if kind == "all_in":
            return Action(RAISE, obs.max_raise_to) if obs.can_raise else Action(CALL)
        if kind == "raise":
            return Action(RAISE, int(a.get("amount", 0))) if obs.can_raise else Action(CALL)
        return Action(CALL) if obs.to_call == 0 else Action(FOLD)
