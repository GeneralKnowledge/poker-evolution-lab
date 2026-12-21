"""E2-C: knowing when the opponent model no longer explains a player (experiments/e2c_prereg.md).

Three pieces, all on public observations only, E2-B's classifier kept frozen as the reference:

1. TypeModel: E2-B's beta-binomial naive Bayes over the 15 known types (same fitted parameters and
   temper) plus one extra hypothesis, "other": a broad per-statistic Beta matched to the whole training
   population. Under "other" any rates are plausible but none is expected, so it only wins when no known
   type explains the counts better (an Occam factor, not a heuristic). Prior weight `pi_other` is chosen
   on development seeds. Output: P(type) for 15 types + P(other); P(other) > 0.5 = "unknown".
2. Tracker: per opponent, cumulative counts after every hand. Every hand it compares the recent window
   (last W hands) with the longer history before it (since the last reset) by a G-test per statistic,
   summed and turned into a z-score (Wilson-Hilferty). z > h for the first time = "change"; the history
   is then reset to the recent window, so the current description is rebuilt from post-change data
   only. A minimum long history and the window length damp reactions to a few unusual hands.
3. E2CAgent = E1-B (conf, 0.4) whose opponent-specific deviation is gated by trust in the description:
   - on a change alarm the bettor's E1-A statistics are replaced by the recent window's counts, so stale
     beliefs stop driving decisions and confidence falls to what the new evidence supports;
   - E1-B's extra call margin is multiplied by (1 - P(other)) for that player, so an opponent no known
     type explains gets E1-A's tested baseline call threshold (not "average": E1-A's own observed
     estimates stay as they are, only the exploitative deviation is withdrawn);
   - adjustments return as evidence builds (confidence and P(other) are recomputed every hand).
   Every alarm and every unknown/known flip is logged (hand, player, reason, numbers).
"""
from __future__ import annotations

import json
import math

from .coldstart import TableModel
from .e1b import E1BAgent
from .opponent_model import PlayerStats

STATS = ["vpip", "pfr", "agg", "fold_to_bet", "wtsd", "cbet", "fold_to_3bet", "stab", "betfold"]
E1A_STATS = STATS[:7]


def lbeta(a, b):
    return math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)


def raw_counts(tm: TableModel, name: str) -> list[float]:
    """Flat [h0, n0, h1, n1, ...] in STATS order (cumulative, unshrunk)."""
    ps = tm.players[name]
    out = []
    for s in E1A_STATS:
        c = ps.stats[s]
        out += [c.hits, c.chances]
    out += list(tm.stab[name]) + list(tm.bluff[name])
    return out


class TypeModel:
    def __init__(self, types: dict, tau: float, other: dict | None = None, pi_other: float = 0.0):
        self.types, self.tau, self.other, self.pi_other = types, tau, other, pi_other

    @classmethod
    def load(cls, path):
        d = json.load(open(path))
        return cls(d["types"], d["tau"], d.get("other"), d.get("pi_other", 0.0))

    def dump(self, path, **extra):
        json.dump({"types": self.types, "tau": self.tau, "other": self.other, "pi_other": self.pi_other, **extra},
                  open(path, "w"), indent=1)

    @staticmethod
    def _ll(par, c):
        x = 0.0
        for i, s in enumerate(STATS):
            h, n = c[2 * i], c[2 * i + 1]
            a, b = par[s]
            x += lbeta(a + h, b + n - h) - lbeta(a, b)
        return x

    def posterior(self, c, open_set=True) -> dict:
        """c = flat counts. Known types share prior (1 - pi_other) equally; 'other' gets pi_other."""
        lp = {t: self.tau * self._ll(par, c) for t, par in self.types.items()}
        if open_set and self.other is not None and self.pi_other > 0:
            k = len(self.types)
            lp = {t: v + math.log((1 - self.pi_other) / k) for t, v in lp.items()}
            lp["other"] = self.tau * self._ll(self.other, c) + math.log(self.pi_other)
        mx = max(lp.values())
        z = sum(math.exp(v - mx) for v in lp.values())
        return {t: math.exp(v - mx) / z for t, v in lp.items()}


def _g(h1, n1, h2, n2):
    p = (h1 + h2) / (n1 + n2)
    g = 0.0
    for h, n in ((h1, n1), (h2, n2)):
        q = h / n
        for x, pq, pp in ((h, q, p), (n - h, 1 - q, 1 - p)):
            if x > 0:
                g += x * math.log(pq / pp)
    return 2 * g


def change_z(recent, older, min_n=5):
    """Summed per-statistic G (recent vs older rates) as an approximate N(0,1) z (Wilson-Hilferty)."""
    G, k = 0.0, 0
    for i in range(len(STATS)):
        h1, n1, h2, n2 = recent[2 * i], recent[2 * i + 1], older[2 * i], older[2 * i + 1]
        if n1 >= min_n and n2 >= min_n:
            G += _g(h1, n1, h2, n2)
            k += 1
    if k == 0:
        return 0.0
    return ((G / k) ** (1 / 3) - (1 - 2 / (9 * k))) / math.sqrt(2 / (9 * k))


class Tracker:
    """Long-term vs recent comparison for one opponent. Feed cumulative counts once per hand."""

    def __init__(self, window=40, h=3.0, min_long=30):
        self.W, self.h, self.min_long = window, h, min_long
        self.hist: list[list[float]] = []
        self.reset_at = 0  # index into hist: counts before it are no longer part of the description
        self.alarms: list[int] = []
        self.last_z = 0.0

    def _diff(self, a, b):
        return [x - y for x, y in zip(self.hist[a], self.hist[b])] if b >= 0 else list(self.hist[a])

    def update(self, cum: list[float]) -> bool:
        self.hist.append(list(cum))
        t = len(self.hist) - 1
        if t - self.reset_at + 1 < self.W + self.min_long:
            self.last_z = 0.0
            return False
        recent = self._diff(t, t - self.W)
        older = self._diff(t - self.W, self.reset_at - 1)
        self.last_z = change_z(recent, older)
        if self.last_z > self.h:
            self.alarms.append(t + 1)  # hands observed when the alarm fired
            self.reset_at = t - self.W + 1
            return True
        return False

    def current(self) -> list[float]:
        t = len(self.hist) - 1
        return self._diff(t, self.reset_at - 1) if t >= 0 else [0.0] * (2 * len(STATS))


class E2CAgent(E1BAgent):
    name = "e2c"

    def __init__(self, seed: int = 0, model_path: str = "results/e2c_typemodel_dev.json", mode: str = "conf",
                 delta: float = 0.4, **kw):
        super().__init__(seed, mode=mode, delta=delta, **kw)
        d = json.load(open(model_path))
        self.types = TypeModel(d["types"], d["tau"], d.get("other"), d["pi_other"])
        self.cfg = d["tracker"]
        self.counts = TableModel()
        self.trackers: dict[str, Tracker] = {}
        self.p_other: dict[str, float] = {}
        self.log: list[dict] = []
        self.hand_no = 0

    def competent_weight(self, obs) -> float:
        w = super().competent_weight(obs)
        bettors = [e.seat for e in obs.history if e.street == obs.street and e.kind == "r" and e.seat != obs.seat]
        if not bettors:
            return w
        return w * (1.0 - self.p_other.get(obs.players[bettors[-1]], 0.0))

    def end_hand(self, result) -> None:
        super().end_hand(result)  # E1-A's model (cumulative unless reset below)
        me = result.players[self.seat] if self.seat < len(result.players) else None
        self.counts.update(result, me=me)
        self.hand_no += 1
        for name in result.players:
            if name == me:
                continue
            tr = self.trackers.setdefault(name, Tracker(self.cfg["window"], self.cfg["h"], self.cfg["min_long"]))
            if tr.update(raw_counts(self.counts, name)):
                cur = tr.current()
                ps = PlayerStats(hands=self.cfg["window"])
                for i, s in enumerate(E1A_STATS):
                    ps.stats[s].hits, ps.stats[s].chances = cur[2 * i], cur[2 * i + 1]
                self.model.players[name] = ps
                self.log.append({"hand": self.hand_no, "player": name, "event": "change", "z": round(tr.last_z, 2)})
            po = self.types.posterior(tr.current()).get("other", 0.0)
            if (po > 0.5) != (self.p_other.get(name, 0.0) > 0.5):
                self.log.append({"hand": self.hand_no, "player": name,
                                 "event": "unknown" if po > 0.5 else "known", "p_other": round(po, 3)})
            self.p_other[name] = po
