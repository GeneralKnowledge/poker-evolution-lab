"""E1-C: the integrated tournament baseline (experiments/e1c_prereg.md). E1-A itself stays frozen.

Three proven or promising parts, combined without retuning any of them:
1. Heads-up seat fix (`HUFixAgent`). E1-A names seats as if seat 1 were always the big blind. Heads-up in
   PokerKit seat 1 is the button (and small blind, first to act preflop) and seat 0 is the big blind, so
   E1-A treats its heads-up button as the big blind and folds ~84% of buttons (docs/engine_audit_2026-12-21.md).
   Fixed: heads-up, seat 1 is named "BTN" (E1-A's button opening width) and seat 0 "BB"; the "big blind
   checked its option = any hand" rule uses seat 0. Nothing changes with three or more players.
2. E1-B's confidence-aware post-flop call threshold (conf, delta 0.4; PR 17, confirmed in cash and SNG).
3. ICM0's tournament layer (PR 2): push/fold at <= 12 bb and ICM-priced commitment calls.

`HUFixAgent` alone ("e1a_hu") isolates part 1; "e1c" is all three. Method resolution order:
E1CAgent -> E1BAgent -> ICM0Agent -> HUFixAgent -> MathematicalAgent, so ICM0's calls to E1-A's preflop
reach the heads-up fix. ICM0's tournament post-flop path calls E1-A's post-flop directly, so E1-C applies
E1-B's margin around that path explicitly (the same temporary call_margin shift E1-B uses).
"""
from __future__ import annotations

from ..environment.actions import CALL, FOLD, RAISE, Action
from ..environment.observations import Obs
from ..strategy import bet_sizing as bs
from ..strategy.equity import preflop_rank
from ..strategy.pot_odds import required_equity
from ..strategy.ranges import OPEN_WIDTH_6, equity_vs_ranges, seat_name
from .base import check_or_fold
from .e1b import E1BAgent
from .icm0 import ICM0Agent
from .mathematical import MathematicalAgent


def seat_name_fixed(seat: int, n: int) -> str:
    if n == 2:
        return "BTN" if seat == 1 else "BB"
    return seat_name(seat, n)


def bb_seat(n: int) -> int:
    return 0 if n == 2 else 1


class HUFixAgent(MathematicalAgent):
    """E1-A with correct heads-up seat names. Identical to E1-A with three or more players."""
    name = "e1a_hu"

    def _ranges(self, obs: Obs):
        if obs.n_players != 2:
            return super()._ranges(obs)
        pre = [e for e in obs.history if e.street == 0]
        raisers = [e.seat for e in pre if e.kind == RAISE]
        widths, keeps = [], []
        for s in range(obs.n_players):
            if s == obs.seat or not obs.active[s]:
                continue
            name = obs.players[s]
            raised = s in raisers
            reraised = raised and raisers.index(s) >= 1
            w = self.model.preflop_width(name, raised, reraised)
            if s == bb_seat(2) and not any(e.seat == s and (e.kind == RAISE or e.to_call > 0) for e in pre):
                w = 1.0  # big blind checked its option: any hand
            agg = self.model.get(name).est("agg")
            keep = 1.0
            for e in obs.history:
                if e.street >= 1 and e.seat == s:
                    if e.kind == RAISE:
                        keep *= min(0.8, max(0.3, 0.30 + 0.5 * agg))
                    elif e.kind == CALL and e.to_call > 0:
                        keep *= 0.75
            widths.append(max(0.02, w))
            keep = 1.0 - self.p["narrow"] * (1.0 - keep)
            keeps.append(max(0.05, keep))
        return widths, keeps

    def _preflop(self, obs: Obs) -> Action:
        if obs.n_players != 2:
            return super()._preflop(obs)
        # E1-A's preflop, line for line, with seat_name_fixed in place of seat_name.
        r = preflop_rank(obs.hole)
        pos = seat_name_fixed(obs.seat, obs.n_players)
        pre = obs.street_events()
        raises = [e for e in pre if e.kind == "r"]
        limpers = [e for e in pre if e.kind == "c" and e.to_call > 0]
        self.last = {"street": 0, "rank": round(r, 3), "pos": pos, "raises": len(raises)}
        if not raises:
            pf = (obs.position() - 0.5) * 2
            width = min(1.0, OPEN_WIDTH_6.get(pos, 0.25) * self.p["open_scale"] * (1 + 0.5 * self.p["position"] * pf))
            if limpers:
                width *= 0.6
            if pos == "BB":
                width = 0.15
            if r >= 1 - width:
                self.last["why"] = "open"
                return bs.open_raise(obs, 2.5 if pos != "SB" else 3.0)
            self.last["why"] = "outside opening range"
            return check_or_fold(obs)
        widths, _ = self._ranges(obs)
        eq = equity_vs_ranges(obs.hole, [], widths, self.samples, self.rng)
        req = required_equity(obs.to_call, obs.pot)
        villain = obs.players[raises[-1].seat]
        self.last.update(eq=round(eq, 3), req=round(req, 3), widths=[round(w, 3) for w in widths])
        if len(raises) < 4 and eq >= 0.58 and len(widths) == 1 or eq >= 0.5 and len(widths) >= 2 and r > 0.97:
            self.last["why"] = "value re-raise"
            if len(raises) >= 3 or obs.my_stack + obs.my_bet <= 25 * obs.bb:
                return bs.all_in(obs)
            return bs.three_bet(obs, 3.0 if obs.position() >= 0.8 else 3.5)
        if self.adapt and len(raises) == 1 and 0.72 <= r < 0.88 and obs.position() >= 0.6:
            f = self.model.get(villain).est("fold_to_3bet")
            if f > 0.6 and self.rng.random() < (f - 0.6) * 2:
                self.last["why"] = f"light 3-bet (villain folds to 3-bets {f:.2f})"
                return bs.three_bet(obs)
        implied = 0.03 if (obs.hole[0][0] == obs.hole[1][0] or obs.hole[0][1] == obs.hole[1][1]) \
            and obs.to_call <= 0.06 * (obs.my_stack + obs.my_bet) else 0.0
        margin = 0.0 if obs.position() >= 0.8 else 0.03
        if eq + implied >= req + margin:
            self.last["why"] = "pot odds call"
            return Action(CALL)
        self.last["why"] = "equity below price"
        return Action(FOLD)


class _ICM0HU(ICM0Agent, HUFixAgent):
    """ICM0 whose E1-A fallbacks use the heads-up fix (for the ICM0+fix ablation and as E1-C's base)."""


class E1CAgent(E1BAgent, _ICM0HU):
    name = "e1c"

    def __init__(self, seed: int = 0, mode: str = "conf", delta: float = 0.4, utility: str = "icm",
                 samples: int = 150, params: dict | None = None):
        ICM0Agent.__init__(self, seed, utility=utility, samples=samples, params=params)
        assert mode in ("uniform", "conf")
        self.mode, self.delta = mode, delta

    def _postflop_t(self, obs: Obs) -> Action:
        if obs.to_call == 0:
            return super()._postflop_t(obs)
        w = 1.0 if self.mode == "uniform" else self.competent_weight(obs)
        extra = self.delta * w
        base = self.p["call_margin"]
        self.p["call_margin"] = base + extra
        try:
            a = super()._postflop_t(obs)
        finally:
            self.p["call_margin"] = base
        self.last["e1b_extra_margin"] = round(extra, 3)
        return a


class E1BHUAgent(E1BAgent, HUFixAgent):
    """E1-B with the heads-up fix, no ICM layer (ablation: what ICM0 adds inside E1-C)."""
    name = "e1b_hu"

    def __init__(self, seed: int = 0, mode: str = "conf", delta: float = 0.4, **kw):
        super().__init__(seed, mode=mode, delta=delta, **kw)
