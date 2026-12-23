"""Sizing candidate V1 (programme priority 3, P0 lead 2): value bets go all in.

P0's decision-loss audit (experiments/p0_loss_map_dev99.md) found one replicated, field-robust sizing lead: when
L1.1 makes a pot-size value bet with no bet to call, going all in instead gains +0.108 [0.055, 0.159] (dev 99) and
+0.132 [0.077, 0.181] (dev 100) ICM buy-ins per SNG, with no field below -0.03. C1/C2 showed that hiding L1.1's size
tell cost 0.04 buy-ins and bought no measurable payout protection; this candidate goes the other way and makes the
value size larger. It widens the tell (all-in = value), so it is judged on the size-reader and over-fold exploiters
as well as on payout.

One change only: when L1.1 has decided to make a value bet with no bet to call and the stack-to-pot ratio is below
`max_spr` (default: no limit), the action is all in instead of bet_frac x pot. Bluffs, checks, calls, raises and
every pre-flop decision are L1.1's (`e1b_hu_sc`), and L1.1's random stream is drawn exactly as before.

    make("e1b_hu_vs", seed)        every value bet all in
    make("e1b_hu_vs:4", seed)      only when SPR < 4
"""
from __future__ import annotations

from ..environment.actions import RAISE
from ..strategy import bet_sizing as bs
from ..strategy.pot_odds import spr
from .l1_shovecall import ShoveCallAgent


class ValueShoveAgent(ShoveCallAgent):
    name = "e1b_hu_vs"

    def __init__(self, seed: int = 0, max_spr: float = float("inf"), **kw):
        super().__init__(seed, **kw)
        self.max_spr = max_spr

    def _postflop(self, obs):
        a = super()._postflop(obs)
        if obs.to_call == 0 and a.kind == RAISE and self.last.get("why") == "value bet":
            eff = min([obs.stacks[s] for s in range(obs.n_players) if obs.active[s] and s != obs.seat] or [0])
            if spr(min(obs.my_stack, eff), obs.pot) < self.max_spr:
                a = bs.all_in(obs)
                self.last["sizing"] = "value shove"
        return a
