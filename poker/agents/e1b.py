"""E1-B post-flop calling variants (diagnostic arms; E1-A itself is unchanged).

Only the post-flop *call* threshold changes; value bets, raises, bluffs and pre-flop play are E1-A's.
- uniform: call_margin + delta everywhere (the "just tighter" comparator).
- conf:    call_margin + delta * w, where w is how sure E1-A's own opponent model is that the player
           who bet into it is a competent (rarely-to-showdown) player:
           w = confidence(wtsd) * clip((WTSD_HI - est(wtsd)) / (WTSD_HI - WTSD_LO), 0, 1).
           Against stations and other weak players w ~ 0, so E1-A's exploitation is kept.
Motivation: results/disagree_report.md (competent tables, E1-A calls where both references fold).
"""
from __future__ import annotations

from .mathematical import MathematicalAgent

WTSD_HI, WTSD_LO = 0.55, 0.35


class E1BAgent(MathematicalAgent):
    name = "e1b"

    def __init__(self, seed: int = 0, mode: str = "conf", delta: float = 0.10, **kw):
        super().__init__(seed, **kw)
        assert mode in ("uniform", "conf")
        self.mode, self.delta = mode, delta

    def competent_weight(self, obs) -> float:
        bettors = [e.seat for e in obs.history if e.street == obs.street and e.kind == "r" and e.seat != obs.seat]
        if not bettors:
            return 0.0
        ps = self.model.get(obs.players[bettors[-1]])
        w = (WTSD_HI - ps.est("wtsd")) / (WTSD_HI - WTSD_LO)
        return ps.confidence("wtsd") * min(1.0, max(0.0, w))

    def _postflop(self, obs):
        if obs.to_call == 0:
            return super()._postflop(obs)
        w = 1.0 if self.mode == "uniform" else self.competent_weight(obs)
        extra = self.delta * w
        base = self.p["call_margin"]
        self.p["call_margin"] = base + extra
        try:
            a = super()._postflop(obs)
        finally:
            self.p["call_margin"] = base
        self.last["e1b_extra_margin"] = round(extra, 3)
        return a
