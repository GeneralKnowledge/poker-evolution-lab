"""Change detection for one binary tendency (M5 basic version).

Keeps a short recent window and a long-run count. A change is flagged when the recent rate differs from the
long-run rate by more than `z` standard errors (two-proportion test, recent vs older history, both needing
`min_n` observations). On a change the older evidence is discounted, so the model follows the new behaviour
instead of averaging it away. Built after the E2-C Tracker idea (branch claude/e2c-open-set), simplified.
"""
from __future__ import annotations

import math
from collections import deque


class ChangeDetector:
    def __init__(self, window: int = 15, z: float = 3.0, min_n: int = 10, discount: float = 0.2):
        self.window, self.z, self.min_n, self.discount = window, z, min_n, discount
        self.recent: deque = deque(maxlen=window)
        self.old_hits = 0.0
        self.old_n = 0.0
        self.changes = 0

    def add(self, hit: bool) -> bool:
        """Record one observation; True if a change was detected (older evidence then discounted)."""
        if len(self.recent) == self.window:
            self.old_hits += self.recent[0]
            self.old_n += 1
        self.recent.append(1.0 if hit else 0.0)
        n1, n2 = len(self.recent), self.old_n
        if n1 < self.min_n or n2 < self.min_n:
            return False
        p1, p2 = sum(self.recent) / n1, self.old_hits / n2
        p = (sum(self.recent) + self.old_hits) / (n1 + n2)
        se = math.sqrt(max(p * (1 - p), 1e-9) * (1 / n1 + 1 / n2))
        if abs(p1 - p2) / se > self.z:
            self.old_hits *= self.discount
            self.old_n *= self.discount
            self.changes += 1
            return True
        return False
