"""E1-A with a calibration layer on its post-flop equity belief (EXPERIMENTAL; E1-A itself stays frozen).

The layer is a table: believed-equity decile -> additive shift, fitted on dev seed 437 (research/e1a_narrowing.py,
results/e1a_calibration.json) from E1-A's own beliefs vs its equity against the hands opponents actually held.
It is applied only where it was fitted: post-flop decisions facing a bet. Everything else is E1-A unchanged.
"""
from __future__ import annotations

import json

from . import mathematical as _m
from .mathematical import MathematicalAgent


class CalibratedMathematicalAgent(MathematicalAgent):
    name = "mathematical_cal"

    def __init__(self, seed: int = 0, table: str = "results/e1a_calibration.json", **kw):
        super().__init__(seed, **kw)
        t = json.load(open(table))
        self.shift = {int(k): v for k, v in t["shift_by_decile"].items()}

    def calibrate(self, e: float) -> float:
        return min(1.0, max(0.0, e + self.shift.get(min(9, int(e * 10)), 0.0)))

    def _postflop(self, obs):
        if obs.to_call <= 0:
            return super()._postflop(obs)
        orig = _m.equity_vs_ranges

        def calibrated(*a, **k):
            raw = orig(*a, **k)
            self._raw_eq = raw
            return self.calibrate(raw)
        _m.equity_vs_ranges = calibrated
        try:
            act = super()._postflop(obs)
        finally:
            _m.equity_vs_ranges = orig
        self.last["eq_raw"] = round(self._raw_eq, 3)
        return act
