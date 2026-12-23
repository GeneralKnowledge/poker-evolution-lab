"""Player model (M3 stage 1 + M5 change handling), basic version.

Counted tendencies come from the existing OpponentModel (Beta posteriors over vpip, pfr, aggression, fold to
a bet, went to showdown, ...), which already sees every public action including hands the player folded.
On top of it:

- `styles(name)`  a soft mixture over six style groups. Each group is a prototype tendency vector; the
                  weights are the posterior given the counted observations (binomial likelihood, uniform
                  prior). Few observations -> a flat mixture. The six groups are a starting vocabulary;
                  tricky is not the same as unpredictable, and data may add groups later.
- change          one ChangeDetector per (player, tendency). When one fires, that tendency's older counts
                  are discounted, so the estimate follows the player's new behaviour.
"""
from __future__ import annotations

import math
from collections import defaultdict

from ..agents.opponent_model import OpponentModel
from ..environment.observations import PublicResult
from .change import ChangeDetector

STATS = ("vpip", "pfr", "agg", "fold_to_bet", "wtsd")
STYLES = {  # prototype rates for STATS
    "nit":     (0.12, 0.09, 0.40, 0.60, 0.22),
    "rock":    (0.18, 0.05, 0.25, 0.55, 0.25),
    "tag":     (0.22, 0.18, 0.55, 0.45, 0.26),
    "lag":     (0.35, 0.27, 0.62, 0.35, 0.28),
    "station": (0.45, 0.08, 0.25, 0.20, 0.40),
    "maniac":  (0.55, 0.40, 0.75, 0.20, 0.35),
}
WATCH = ("vpip", "agg", "fold_to_bet")  # tendencies watched for change


class PlayerModel:
    def __init__(self, discount: float = 0.2):
        self.base = OpponentModel()
        self.detectors: dict = defaultdict(lambda: ChangeDetector(discount=discount))
        self.discount = discount
        self.change_log: list[tuple[str, str, int]] = []

    def get(self, name: str):
        return self.base.get(name)

    def update(self, res: PublicResult) -> None:
        before = {n: {s: (self.base.get(n).stats[s].hits, self.base.get(n).stats[s].chances) for s in WATCH}
                  for n in res.players}
        self.base.update(res)
        for n in res.players:
            ps = self.base.get(n)
            for s in WATCH:
                h0, c0 = before[n][s]
                dh, dc = ps.stats[s].hits - h0, ps.stats[s].chances - c0
                for i in range(int(round(dc))):
                    if self.detectors[(n, s)].add(i < dh):
                        c = ps.stats[s]
                        c.hits *= self.discount
                        c.chances *= self.discount
                        self.change_log.append((n, s, ps.hands))

    def hands(self, name: str) -> int:
        return self.base.get(name).hands

    def styles(self, name: str) -> dict[str, float]:
        ps = self.base.get(name)
        logp = {}
        for g, proto in STYLES.items():
            ll = 0.0
            for s, p in zip(STATS, proto):
                c = ps.stats[s]
                ll += c.hits * math.log(p) + (c.chances - c.hits) * math.log(1 - p)
            logp[g] = ll
        m = max(logp.values())
        z = sum(math.exp(v - m) for v in logp.values())
        return {g: math.exp(v - m) / z for g, v in logp.items()}

    def est(self, name: str, stat: str) -> float:
        return self.base.get(name).est(stat)
