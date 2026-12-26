"""Candidate O2: L1.1 with the fixed-mixture range observer as its equity input. Nothing else changes.

Parent: L1.1 (`e1b_hu_sc`, frozen). The ONLY change: wherever L1.1 computes equity against its modelled opponent
ranges (`equity_vs_ranges` in mathematical.py, e1b_hu.py and l1_shovecall.py: pre-flop facing a raise, post-flop,
and the stack-aware shove response), O2 computes it against the fixed-mixture observer's ranges for the same
opponents instead (`poker.reads.selfcheck.SelfCheck` on results/range_v2_tables.json, forget 0.995, prior weights
.4/.3/.2/.1 used as FIXED weights; O1 validated this as a holding/range input, experiments/o1_*).

Kept identical on purpose: the number of equity draws (the same `samples` the parent passes), every threshold,
margin, ICM utility, sizing rule, opening range, the shove-response decision rule and its trigger. No shove-aware or
size-aware logic is added (that is O3). Where the observer has no range for an opponent the parent's own range is
used for that call and the event is counted (`fallbacks`).

Mechanics: the three parent modules call `equity_vs_ranges` by module-level name. Importing this module replaces
that name with a dispatcher that is the original function, unchanged, unless an O2 agent is inside its own act();
so every other agent in the same process (including L1.1 opponents) is unaffected (tested).
"""
from __future__ import annotations

import math

from poker.agents import e1b_hu as _m_e1b_hu
from poker.agents import l1_shovecall as _m_sc
from poker.agents import mathematical as _m_math
from poker.agents.l1_shovecall import ShoveCallAgent
from poker.reads import ranges as R
from poker.reads.player import PlayerModel
from poker.reads.selfcheck import PRIOR, SelfCheck
from poker.strategy import ranges as _m_ranges

from ..investigate.rangecal import FORGET, _tables, mixture_equity

_ORIGINAL = _m_ranges.equity_vs_ranges
_ACTIVE: list = []  # stack of O2 agents currently inside act()


def _dispatch(hole, board, widths, samples, rng, keeps=None):
    if not _ACTIVE:
        return _ORIGINAL(hole, board, widths, samples, rng, keeps)
    return _ACTIVE[-1]._equity(hole, board, widths, samples, rng, keeps)


for _mod in (_m_math, _m_e1b_hu, _m_sc):
    if getattr(_mod, "equity_vs_ranges", None) is not _dispatch:
        _mod.equity_vs_ranges = _dispatch


class O2Agent(ShoveCallAgent):
    name = "o2_fixmix"

    def __init__(self, seed: int = 0, **kw):
        super().__init__(seed, **kw)
        self.obs_model = PlayerModel()
        self.sc = SelfCheck(_tables(), prior=PRIOR, forget=FORGET)
        self.hand_no = 0
        self._obs = None
        self.counts.update(observer_equity=0, fallbacks=0)

    def new_hand(self, seat, n):
        self.hand_no += 1
        super().new_hand(seat, n)

    def end_hand(self, result):
        self.obs_model.update(result)
        super().end_hand(result)

    def act(self, obs):
        stats = {s: R.player_stats(self.obs_model, obs.players[s]) for s in range(obs.n_players) if s != obs.seat}
        seen = {s: self.obs_model.hands(obs.players[s]) for s in stats}
        self.sc.observe(obs, lambda s: (stats[s]["vpip"], seen[s]), self.hand_no)
        self._obs = obs
        self._last_input = "parent"
        _ACTIVE.append(self)
        try:
            a = super().act(obs)
        finally:
            _ACTIVE.pop()
            self._obs = None
        if isinstance(getattr(self, "last", None), dict) and "eq" in self.last:
            self.last["equity_input"] = getattr(self, "_last_input", "parent")
        return a

    def _fixed_range(self, s) -> dict | None:
        obs = self._obs
        per = self.sc.lw.get(s)
        if per is None or not obs.active[s]:
            return None
        dead = set(obs.hole) | set(obs.board)
        live = [i for i in per[0] if not (set(R.combos()[i][0]) & dead)]
        if not live:
            return None
        mix = dict.fromkeys(live, 0.0)
        for k, lw in enumerate(per):
            m = max(lw[i] for i in live)
            e = {i: math.exp(lw[i] - m) for i in live}
            z = sum(e.values())
            for i in live:
                mix[i] += PRIOR[k] * e[i] / z
        n = len(live)
        return {i: (1 - R.EPS) * v + R.EPS / n for i, v in mix.items()}

    def _equity(self, hole, board, widths, samples, rng, keeps):
        obs = self._obs
        live = [s for s in range(obs.n_players) if s != obs.seat and obs.active[s]]
        if len(widths) == len(live):
            seats = live
        elif len(widths) == 1:  # shove response: the lone shover (the last pre-flop raiser)
            raisers = [e.seat for e in obs.history if e.street == 0 and e.kind == "r" and e.seat != obs.seat]
            seats = raisers[-1:]
        else:
            seats = []
        dists = [self._fixed_range(s) for s in seats]
        if not seats or any(d is None for d in dists):
            self.counts["fallbacks"] += 1
            self._last_input = "parent (fallback)"
            return _ORIGINAL(hole, board, widths, samples, rng, keeps)
        self.counts["observer_equity"] += 1
        self._last_input = "observer"
        return mixture_equity(hole, board, dists, samples, rng)
