"""E2-A cold-start agent ("cold"): E1-A's decision engine with an uncertainty-aware opponent model.

What changes compared with E1-A (E1-A itself is untouched):
1. Hierarchical shrinkage: a player's estimate shrinks towards the *table* (all opponents seen at this
   table), and the table towards the population prior. A passive table therefore moves every unknown
   player's estimate before any one of them has much data.
2. Bluff evidence, "unknown != average": a hand where a player bet post-flop and later folded counts as
   one bluff; a bet whose hand is shown is scored by the shown hand's equity against one random hand
   on the board at that street (< 0.45 = bluff); bets that win uncontested are not counted (showdown-only
   scoring would miss every abandoned bluff). Until a player has such evidence, no bluff assumption
   is made and the call threshold is E1-A's.
3. Evidence-gated call threshold: facing a bet, call_margin += delta * c * (S0 - r) / S0 (clipped to
   +-delta), r = the bettor's posterior rate of betting when checked to post-flop (population S0 = 0.40,
   prior strength 4), c = n/(n + 10). Bettors who rarely bet when checked to (value-heavy) -> fold more;
   frequent bettors (bluff-heavy) -> call more; no observations -> no shift. Unlike E1-B's showdown
   signal, this separates the value bettor (0.41) from the matched-showdown bluffer (0.72).
   The direct bluff evidence above is kept for the belief log and E2-B, not used for decisions.
4. A belief log: each time a tracked estimate moves by >= 0.05 it records (hand, player, stat, old,
   new, observations), so a supervisor can see why the bot's view of a player changed.
"""
from __future__ import annotations

from collections import defaultdict

from ..environment.observations import PublicResult
from ..strategy.equity import equity
from .mathematical import MathematicalAgent
from .opponent_model import PRIORS, OpponentModel, PlayerStats

TABLE_K = 8.0      # strength of the table mean in a player's estimate (observations)
B0, BK = 0.30, 4.0  # bluff-evidence prior and its strength (logged, not used for decisions)
S0, SK = 0.40, 4.0  # population rate of betting when checked to post-flop, and its prior strength
BLUFF_EQ = 0.45
TRACK = ("vpip", "pfr", "agg", "fold_to_bet", "wtsd")


class _Blend:
    """PlayerStats view whose estimates shrink to the table mean, then to the population prior."""

    def __init__(self, ps: PlayerStats, table: dict):
        self.ps, self.table, self.hands = ps, table, ps.hands

    def est(self, name: str) -> float:
        c = self.ps.stats[name]
        return (c.hits + TABLE_K * self.table[name]) / (c.chances + TABLE_K)

    def confidence(self, name: str) -> float:
        return self.ps.confidence(name)

    @property
    def stats(self):
        return self.ps.stats


class TableModel(OpponentModel):
    def __init__(self):
        super().__init__()
        self.bluff = defaultdict(lambda: [0.0, 0.0])  # name -> [bluff evidence, bets with evidence]
        self.stab = defaultdict(lambda: [0.0, 0.0])   # name -> [bets, chances] when checked to post-flop
        self.hand_no = 0
        self.log: list[dict] = []
        self.me: str | None = None

    def table_mean(self, name: str) -> float:
        p, k = PRIORS[name]
        others = [ps for nm, ps in self.players.items() if nm != self.me]
        hits = sum(ps.stats[name].hits for ps in others)
        n = sum(ps.stats[name].chances for ps in others)
        return (hits + p * k) / (n + k)

    def get(self, name: str):
        return _Blend(self.players[name], {s: self.table_mean(s) for s in PRIORS})

    def preflop_width(self, name: str, raised: bool, reraised: bool) -> float:
        ps = self.get(name)
        w = ps.est("pfr") if raised else ps.est("vpip")
        if reraised:
            w *= 0.4
        return max(0.03, min(1.0, w))

    def postflop_narrow(self, name: str) -> float:
        return min(0.95, 0.45 + 0.6 * self.get(name).est("agg"))

    def bluff_share(self, name: str) -> tuple[float, float]:
        b, n = self.bluff[name]
        return (b + B0 * BK) / (n + BK), n

    def update(self, res: PublicResult, me: str | None = None) -> None:
        self.me = me if me is not None else self.me
        before = {nm: {s: self.get(nm).est(s) for s in TRACK} for nm in res.players if nm != me}
        super().update(res)
        self.hand_no += 1
        for seat in range(res.n_players):
            name = res.players[seat]
            if name == me:
                continue
            for e in res.history:
                if e.seat == seat and e.street >= 1 and e.to_call == 0:
                    self.stab[name][0] += 1.0 if e.kind == "r" else 0.0
                    self.stab[name][1] += 1.0
            bets = [e for e in res.history if e.seat == seat and e.street >= 1 and e.kind == "r"]
            if not bets:
                continue
            rec = self.bluff[name]
            folded_later = any(e.seat == seat and e.kind == "f" for e in res.history)
            cards = res.shown[seat]
            if folded_later:  # bet, met resistance, gave up: observable without a showdown
                rec[0] += 1.0
                rec[1] += 1.0
            elif cards:
                for e in bets:
                    board = res.board[: {1: 3, 2: 4, 3: 5}[e.street]]
                    rec[0] += 1.0 if equity(cards, board, 1, 150, _RNG) < BLUFF_EQ else 0.0
                    rec[1] += 1.0
            # bets that won uncontested reveal nothing and are not counted ("unknown", not "value")
        for nm, old in before.items():
            ps = self.get(nm)
            for s, v in old.items():
                new = ps.est(s)
                if abs(new - v) >= 0.05:
                    self.log.append({"hand": self.hand_no, "player": nm, "stat": s, "old": round(v, 3),
                                     "new": round(new, 3), "obs": int(ps.stats[s].chances)})


import random as _random  # noqa: E402

_RNG = _random.Random(0)  # scoring shown hands only; never affects decisions directly


class ColdStartAgent(MathematicalAgent):
    name = "cold"

    def __init__(self, seed: int = 0, delta: float = 0.4, asym: bool = False, **kw):
        super().__init__(seed, **kw)
        self.model = TableModel()
        self.delta = delta
        self.asym = asym  # v2: only ever fold more (never call more on evidence of frequent betting)

    def act(self, obs):
        self.model.me = obs.players[obs.seat]
        return super().act(obs)

    def end_hand(self, result: PublicResult) -> None:
        self.model.update(result, me=result.players[self.seat] if self.seat < len(result.players) else None)

    def call_shift(self, obs) -> float:
        """Facing a bet: + = fold more (bettor bets less often than the population when checked to, i.e.
        bets are value-heavy), - = call more (bets more often, so more of them are bluffs). Weighted by
        how many checked-to chances we have seen for this bettor; an unknown bettor gets no shift."""
        bettors = [e.seat for e in obs.history if e.street == obs.street and e.kind == "r" and e.seat != obs.seat]
        if not bettors:
            return 0.0
        b, n = self.model.stab[obs.players[bettors[-1]]]
        if n == 0:
            return 0.0
        rate = (b + S0 * SK) / (n + SK)
        c = n / (n + 10.0)
        lo = 0.0 if self.asym else -self.delta
        return max(lo, min(self.delta, self.delta * c * (S0 - rate) / S0))

    def _postflop(self, obs):
        if obs.to_call == 0:
            return super()._postflop(obs)
        extra = self.call_shift(obs)
        base = self.p["call_margin"]
        self.p["call_margin"] = base + extra
        try:
            a = super()._postflop(obs)
        finally:
            self.p["call_margin"] = base
        self.last["cold_call_shift"] = round(extra, 3)
        return a
