"""Balanced-sizing candidate (grand plan M1 probe P1 and M2 exploiter X1; stream C, user decision 21 Dec 19:27).

The Level 1 reference sizes its first post-flop bet by hand class: value bets are pot-sized (all-in below
SPR 1.2) and bluffs are half-pot, so the size tells an observer what it holds (probe P1: half-pot bets are 52%
weak hands against a 12% base rate; X1 size reader +96 to +99 bb/100 heads-up).

This candidate makes exactly one change: when the reference has decided to bet (value bet or bluff /
continuation bet, with no bet to call), the size no longer depends on which: all-in if SPR < 1.2, otherwise
`size` x pot for both. Whether to bet, and every other decision (pre-flop, calls, raises, folds), is the
reference's, and the random generator is drawn exactly as the reference draws it. Ranges and the over-fold
leak (probe P3) are a separate promotion gate and are not touched here.

    make("e1b_hu_bal", seed)           size 0.75 x pot
    make("e1b_hu_bal:0.5", seed)       size 0.5 x pot
"""
from __future__ import annotations

from ..environment.actions import RAISE
from ..strategy import bet_sizing as bs
from ..strategy.pot_odds import spr
from .e1b_hu import E1BHUAgent

BETS = ("value bet", "bluff / continuation bet")


class BalancedSizingAgent(E1BHUAgent):
    name = "e1b_hu_bal"

    def __init__(self, seed: int = 0, size: float = 0.75, **kw):
        super().__init__(seed, **kw)
        self.size = size

    def _postflop(self, obs):
        a = super()._postflop(obs)
        if obs.to_call == 0 and a.kind == RAISE and self.last.get("why") in BETS:
            eff = min([obs.stacks[s] for s in range(obs.n_players) if obs.active[s] and s != obs.seat] or [0])
            a = bs.all_in(obs) if spr(min(obs.my_stack, eff), obs.pot) < 1.2 else bs.bet(obs, self.size)
            self.last["sizing"] = "balanced"
        return a


class MixedSizingAgent(E1BHUAgent):
    """Sizing policy 2 of 3 (user, 21 Dec 20:49): multiple sizes with CONTROLLED mixing. When the reference bets
    (value or bluff, no bet to call), the size is drawn from `sizes` with fixed probabilities that do not depend
    on the hand (all-in below SPR 1.2). The draw uses its own generator, so the reference's decisions and random
    stream are unchanged; the intended mix is declared (probe P2/P4 check it is honoured).

        make("e1b_hu_mix", seed)    0.5 or 1.0 x pot, 50/50
    """
    name = "e1b_hu_mix"
    SIZES = ((0.5, 0.5), (1.0, 0.5))

    def __init__(self, seed: int = 0, **kw):
        super().__init__(seed, **kw)
        import random
        self.size_rng = random.Random(seed ^ 0x5A5A5A)

    def _postflop(self, obs):
        a = super()._postflop(obs)
        if obs.to_call == 0 and a.kind == RAISE and self.last.get("why") in BETS:
            eff = min([obs.stacks[s] for s in range(obs.n_players) if obs.active[s] and s != obs.seat] or [0])
            if spr(min(obs.my_stack, eff), obs.pot) < 1.2:
                a = bs.all_in(obs)
            else:
                x, acc = self.size_rng.random(), 0.0
                for size, p in self.SIZES:
                    acc += p
                    if x < acc:
                        break
                a = bs.bet(obs, size)
                self.last["size_mix"] = size
            self.last["sizing"] = "mixed"
        return a


class OpponentSizingAgent(E1BHUAgent):
    """Sizing policy 3 of 3: opponent-sensitive. Heads-up against an opponent the player model has seen for at
    least `min_hands` hands and whose style mixture puts >= 0.6 on the non-observant groups (station, rock,
    maniac: players who do not adjust to sizes), keep the reference's hand-dependent sizes (take the value);
    against everyone else, and whenever evidence is thin or the pot is multiway, use one size (0.75 x pot) for
    value and bluffs. The reason records which branch was used and why.

        make("e1b_hu_opp", seed)
    """
    name = "e1b_hu_opp"
    NON_OBSERVANT = ("station", "rock", "maniac")

    def __init__(self, seed: int = 0, min_hands: int = 20, size: float = 0.75, **kw):
        super().__init__(seed, **kw)
        from ..reads.player import PlayerModel
        self.reads, self.min_hands, self.size = PlayerModel(), min_hands, size

    def end_hand(self, result) -> None:
        super().end_hand(result)
        self.reads.update(result)

    def _postflop(self, obs):
        a = super()._postflop(obs)
        if not (obs.to_call == 0 and a.kind == RAISE and self.last.get("why") in BETS):
            return a
        opp = [s for s in range(obs.n_players) if s != obs.seat and obs.active[s]]
        if len(opp) == 1:
            name = obs.players[opp[0]]
            n = self.reads.hands(name)
            st = self.reads.styles(name)
            share = sum(st[g] for g in self.NON_OBSERVANT)
            if n >= self.min_hands and share >= 0.6:
                self.last["sizing"] = f"reference sizes vs non-observant opponent ({share:.2f}, {n} hands)"
                return a
            why = "thin evidence" if n < self.min_hands else f"observant opponent ({share:.2f})"
        else:
            why = "multiway"
        eff = min([obs.stacks[s] for s in opp] or [0])
        a = bs.all_in(obs) if spr(min(obs.my_stack, eff), obs.pot) < 1.2 else bs.bet(obs, self.size)
        self.last["sizing"] = f"balanced ({why})"
        return a
