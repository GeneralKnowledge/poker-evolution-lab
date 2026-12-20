"""Experiment C / D1 arms: how much does E1-A's compute buy, and does spending it adaptively beat spending it evenly?

E1-A itself stays frozen; these are subclasses.
  lite      exploit = 0, no opponent statistics (adapt off), equity against random hands, fixed samples
  stats     + opponent statistics (adapt on, exploit 1), still equity against random hands
  full      + range equity = E1-A as it is (fixed samples)
  adaptive  = full, but samples per equity call chosen by a simple rule: n0 samples first; if the estimate is within
            `delta` standard errors of a decision threshold, or the pot is at least `pot` big blinds, top up to n1
            ("thinking mode"). n0/n1 are calibrated so the measured mean CPU time per decision equals `full`.

Every agent records measured CPU time (time.process_time) and samples per decision in `self.stats`.
"""
from __future__ import annotations

import math
import time

from ..strategy.pot_odds import required_equity
from . import mathematical as _m
from .mathematical import MathematicalAgent


class ThinkingAgent(MathematicalAgent):
    name = "thinking"

    def __init__(self, seed: int = 0, mode: str = "full", samples: int = 150, n0: int = 60, n1: int = 300,
                 delta: float = 1.5, pot_bb: float = 1e9):
        assert mode in ("lite", "stats", "full", "adaptive")
        lite = mode == "lite"
        super().__init__(seed, samples=samples, adapt=not lite, params={"exploit": 0.0} if lite else None)
        self.mode, self.n0, self.n1, self.delta, self.pot_bb = mode, n0, n1, delta, pot_bb
        self.stats = {"decisions": 0, "cpu_s": 0.0, "samples": 0, "equity_calls": 0, "thinking": 0}
        self._obs = None

    def _ranges(self, obs):
        widths, keeps = super()._ranges(obs)
        if self.mode in ("lite", "stats"):
            return [1.0] * len(widths), [1.0] * len(keeps)
        return widths, keeps

    def _thresholds(self, obs, n_opp):
        P = self.p
        req = required_equity(obs.to_call, obs.pot)
        if obs.street == 0:
            return [req, req + 0.03, 0.5, 0.58]
        if obs.to_call == 0:
            return [P["value_hu"] + P["value_step"] * (n_opp - 1), 0.45, 0.3]
        return [P["raise_hu"] + 0.07 * (n_opp - 1), req + P["call_margin"] + 0.03 * (n_opp - 1),
                req + P["call_margin"] + 0.02 + 0.03 * (n_opp - 1)]

    def act(self, obs):
        self._obs = obs
        t0 = time.process_time()
        orig = _m.equity_vs_ranges
        agent = self

        def counted(hole, board, widths, samples, rng, keeps=None):
            agent.stats["equity_calls"] += 1
            if agent.mode != "adaptive":
                agent.stats["samples"] += samples
                return orig(hole, board, widths, samples, rng, keeps)
            e0 = orig(hole, board, widths, agent.n0, rng, keeps)
            n = agent.n0
            se = math.sqrt(max(e0 * (1 - e0), 0.02) / agent.n0)
            close = any(abs(e0 - t) < agent.delta * se for t in agent._thresholds(obs, len(widths)))
            if close or obs.pot >= agent.pot_bb * obs.bb:
                extra = agent.n1 - agent.n0
                e1 = orig(hole, board, widths, extra, rng, keeps)
                e0 = (e0 * agent.n0 + e1 * extra) / agent.n1
                n = agent.n1
                agent.stats["thinking"] += 1
                agent.last_thinking = True
            agent.stats["samples"] += n
            return e0

        _m.equity_vs_ranges = counted
        try:
            a = super().act(obs)
        finally:
            _m.equity_vs_ranges = orig
        self.stats["cpu_s"] += time.process_time() - t0
        self.stats["decisions"] += 1
        return a
