"""Experiment D: bounded exploitation on a robust base.

The router fallback (confirmed robust in ABR3: exploiters win ~0 from it) plays by default. PPO s48 (strong against
weak fields, heavily exploitable) takes over only when its own opponent features say the table is weak:
P(weak table) >= `p_min` from a logistic gate on s48's opponent features, and at least `min_hands` hands seen.
Both policies see every observation and hand result so their state stays current; only the chosen action is played.
D2 adds a stop-loss: once the hands in which s48's action was played have lost `stop_bb` big blinds in total, the
agent returns to the router for the rest of the session. Gate and thresholds are fixed before evaluation (research/d_bounded.py, results/d_gate.json).
"""
from __future__ import annotations

import json
import math

import numpy as np

from .base import Agent

FEATS = ["opp_vpip_mean", "opp_pfr_mean", "opp_agg_mean", "opp_fold_to_bet_min", "opp_fold_to_bet_mean",
         "opp_confidence_mean"]


class BoundedExploitAgent(Agent):
    name = "bounded"

    def __init__(self, seed: int = 0, port: int = 8090, gate: str = "results/d_gate.json",
                 router: str = "results/fallback_router.json", s48: str = "training/checkpoints/ppo_s48.npz",
                 stop_bb: float | None = None):
        super().__init__(seed)
        from poker.representation.features import NAMES
        from tournaments.opponents import make
        self.base = make(f"fallback:{port},router,{router}", seed + 11)
        self.expl = make(f"neural:{s48}", seed + 12)
        g = json.load(open(gate))
        self.w, self.b = np.asarray(g["w"], dtype=np.float64), float(g["b"])
        self.mu, self.sd = np.asarray(g["mu"]), np.asarray(g["sd"])
        self.p_min, self.min_hands = float(g["p_min"]), int(g["min_hands"])
        self.idx = [NAMES.index(f) for f in FEATS]
        self.hands = 0
        self.stop_bb = stop_bb  # D2: stop-loss in big blinds (None = experiment D, no stop-loss)
        self.s48_net_bb = 0.0  # result of every hand in which s48's action was played at least once
        self.stopped = False
        self._used_s48 = False
        self.stats = {"decisions": 0, "exploit": 0, "stopped": 0}
        self.last = {}

    def new_hand(self, seat, n):
        super().new_hand(seat, n)
        self._used_s48 = False
        self.base.new_hand(seat, n)
        self.expl.new_hand(seat, n)

    def p_weak(self) -> float:
        x = (np.asarray([float(self.expl.last_x[i]) for i in self.idx]) - self.mu) / self.sd
        return 1.0 / (1.0 + math.exp(-(float(self.w @ x) + self.b)))

    def act(self, obs):
        a_base = self.base.act(obs)
        a_expl = self.expl.act(obs)
        p = self.p_weak()
        use = self.hands >= self.min_hands and p >= self.p_min and not self.stopped
        self._used_s48 |= use
        self.stats["decisions"] += 1
        self.stats["exploit"] += use
        self.last = {"p_weak": round(p, 3), "choice": "s48" if use else "router"}
        return a_expl if use else a_base

    def end_hand(self, result):
        self.hands += 1
        if self._used_s48:
            self.s48_net_bb += result.payoffs[self.seat] / result.bb
            if self.stop_bb is not None and self.s48_net_bb <= -self.stop_bb and not self.stopped:
                self.stopped = True  # back to the router for the rest of the session
                self.stats["stopped"] = 1
        self.base.end_hand(result)
        self.expl.end_hand(result)
