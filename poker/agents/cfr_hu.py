"""Heads-up short-stack preflop from the staged CFR+ solutions; everything else from the frozen reference.

Spec "cfr_hu:<stage>[,<max_bb>]" with stage pushfold | limp | minraise | reshove (poker/cfr/hu_preflop.py),
max_bb default 20. The solver plays only heads-up preflop decisions whose situation is inside its game:
effective stack <= max_bb and every earlier action on the tree. Anything else (deeper stacks, an action the
tree does not contain, post-flop) goes to E1-B + heads-up fix, and the reason is counted, so a restricted
action space is never mistaken for a strategic weakness.
"""
from __future__ import annotations

import os
from functools import lru_cache

import numpy as np

from ..cfr.hu_preflop import HUPreflop
from ..cfr.pushfold import INDEX, class_of, equity_matrix, weights
from ..environment.actions import CALL, FOLD, RAISE, Action
from ..environment.observations import Obs
from .e1c import E1BHUAgent

CACHE = os.path.join(os.path.dirname(__file__), "..", "..", "results", "cfr", "pushfold_equity_5000.json")


@lru_cache(maxsize=None)
def _game():
    return weights(), equity_matrix(5000, cache=CACHE)


@lru_cache(maxsize=None)
def solution(stage: str, S: int, ante_q: int) -> dict:
    """Average strategy at integer effective stack S bb and ante ante_q/100 bb (solved once per process)."""
    W, E = _game()
    g = HUPreflop(stage, float(S), E, W, ante=ante_q / 100)
    g.solve(600)
    return {"strategy": g.average(), "actions": {n.name: list(n.actions) for n in g.nodes},
            "exploitability": g.exploitability()}


class CFRHUAgent(E1BHUAgent):
    name = "cfr_hu"

    def __init__(self, seed: int = 0, stage: str = "pushfold", max_bb: float = 20.0, **kw):
        super().__init__(seed, **kw)
        self.stage, self.max_bb = stage, max_bb
        self.counts: dict[str, int] = {}

    def _count(self, k):
        self.counts[k] = self.counts.get(k, 0) + 1

    def act(self, obs: Obs) -> Action:
        if obs.n_players != 2:
            return super().act(obs)
        if obs.street != 0:
            self._count("postflop")
            return super().act(obs)
        node, why = self._node(obs)
        if node is None:
            self._count("fallback:" + why)
            return super().act(obs)
        S, ante_q = self._depth(obs)
        sol = solution(self.stage, S, ante_q)
        acts = sol["actions"][node]
        probs = sol["strategy"][node][INDEX[class_of(*obs.hole)]]
        a = acts[int(self.rng.choices(range(len(acts)), weights=list(probs))[0])]
        self._count(f"solver:{node}:{a}")
        self.last = {"why": f"cfr_hu {self.stage} {node} -> {a}", "S": S, "probs": [round(float(p), 3) for p in probs]}
        if a == "fold":
            return Action(FOLD) if obs.to_call > 0 else Action(CALL)
        if a in ("limp", "check", "call"):
            return Action(CALL)
        if a == "jam":
            return Action(RAISE, obs.max_raise_to) if obs.can_raise else Action(CALL)
        if a == "raise2":
            return Action(RAISE, 2 * obs.bb) if obs.can_raise else Action(CALL)
        raise AssertionError(a)

    def _depth(self, obs: Obs) -> tuple[int, int]:
        start = obs.start_stacks or [s + b for s, b in zip(obs.stacks, obs.bets)]
        S = min(start) / obs.bb
        return max(2, min(int(round(S)), int(self.max_bb))), int(round(100 * (obs.ante or 0) / obs.bb))

    def _node(self, obs: Obs) -> tuple[str | None, str]:
        start = obs.start_stacks or [s + b for s, b in zip(obs.stacks, obs.bets)]
        if min(start) / obs.bb > self.max_bb + 0.5:
            return None, "deep"
        if obs.sb * 2 != obs.bb and obs.sb:
            return None, "blinds"
        pre = [e for e in obs.history if e.street == 0]
        btn, bb = 1, 0  # PokerKit heads-up: seat 1 = button / small blind, seat 0 = big blind
        seq = []
        for e in pre:
            if e.kind == "f":
                return None, "after_fold"
            if e.kind == "c":
                seq.append("limp" if e.seat == btn and not seq else "call" if seq and seq[-1] == "raise2" else "check")
            elif e.kind == "r":
                if e.amount >= min(start):
                    seq.append("jam")
                elif e.amount == 2 * obs.bb and e.seat == btn and not seq:
                    seq.append("raise2")
                else:
                    return None, "off_tree_size"
        path = {(): "r", ("jam",): "rj", ("limp",): "rl", ("limp", "jam"): "rlj", ("raise2",): "rr",
                ("raise2", "jam"): "rrj"}.get(tuple(seq))
        if path is None:
            return None, "off_tree_line"
        me = obs.seat
        if (path in ("r", "rlj", "rrj")) != (me == btn):
            return None, "state"
        sol_actions = solution(self.stage, *self._depth(obs))["actions"]
        if path not in sol_actions:
            return None, "not_in_stage"
        return path, ""
