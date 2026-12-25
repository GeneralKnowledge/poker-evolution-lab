"""Candidate X3: L1.1 + a hand-level belief test on heads-up river value bets.

From the strong-bot source study (Slumbot2019 / Sharingan keep one weight per hole pair) and its offline checks on
PR 29's Slumbot replay (`experiments/belief_x1x2_result.md`, `experiments/belief_ablation_result.md`): L1.1's
river value bet compares its equity against the WHOLE range it assumes (stated 0.76) while only the hands that
continue matter (actual 0.47).

This candidate changes ONE spot: the river, one opponent left, nothing to call, and L1.1 has chosen "value bet".
There it builds the general belief of arm A3 (`poker/strategy/beliefs.py`):
  prior      L1.1's own preflop width for the opponent (the same number L1.1 used), 5% uniform floor;
  updates    the opponent's responses to bets on the flop, turn and river of this hand (call / raise), with a
             potential-aware strength and P(continue | h) = sigmoid(8 (strength - t)), t matched to the opponent's
             continue rate for that street and bet-size bucket, tremble 0.05;
  rates      counted online per opponent from every finished hand (responses to bets), shrunk to a prior
             (continue 0.50, raise 0.08) with weight 20 responses per cell. No rates fitted on Slumbot.
Then, with B = L1.1's bet and P = the pot,
  EV(bet)   = P(fold) P + sum_h b(h) P(cont | h) [win_h (P + 2B) - B]
  EV(check) = equity vs the whole belief x P        (check-down; the frozen X2 primary rule)
and it checks instead of betting when EV(bet) <= EV(check). Everything else is L1.1 (`e1b_hu_sc`) unchanged.

    make("e1b_hu_rb", seed)
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np

from ..environment.actions import CALL, Action
from ..environment.observations import Obs, PublicResult
from ..strategy import beliefs as B
from .l1_shovecall import ShoveCallAgent

PRIOR_CONT, PRIOR_RAISE, PRIOR_N = 0.50, 0.08, 20.0


def responses(history, seat=None):
    """Post-flop responses to a bet: (street, seat, kind, facing fraction of the pot before the bet)."""
    for e in history:
        if e.street >= 1 and e.to_call > 0 and e.kind in ("f", "c", "r") and (seat is None or e.seat == seat):
            yield e.street, e.seat, e.kind, e.to_call / max(1, e.pot_before - e.to_call)


class RiverBeliefAgent(ShoveCallAgent):
    name = "e1b_hu_rb"

    def __init__(self, seed: int = 0, **kw):
        super().__init__(seed, **kw)
        self.resp = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))  # name -> (street, bucket) -> [n, cont, raise]
        self.rb_counts = {"spots": 0, "checked": 0}

    def end_hand(self, result: PublicResult) -> None:
        super().end_hand(result)
        for st, seat, kind, frac in responses(result.history):
            c = self.resp[result.players[seat]][(st, B.size_bucket(frac))]
            c[0] += 1
            c[1] += kind != "f"
            c[2] += kind == "r"

    def rates(self, name, st, frac):
        n, cont, rai = self.resp[name][(st, B.size_bucket(frac))]
        return ((cont + PRIOR_N * PRIOR_CONT) / (n + PRIOR_N), (rai + PRIOR_N * PRIOR_RAISE) / (n + PRIOR_N))

    def _postflop(self, obs: Obs):
        a = super()._postflop(obs)
        if obs.street != 3 or obs.to_call != 0 or self.last.get("why") != "value bet" or a.kind != "r":
            return a
        opp = [s for s in range(obs.n_players) if s != obs.seat and obs.active[s]]
        if len(opp) != 1:
            return a
        v = opp[0]
        name = obs.players[v]
        self.rb_counts["spots"] += 1
        dead = B.dead_mask(list(obs.hole) + list(obs.board))
        b = B.prior(self.last["widths"][0], dead)
        boards = {1: obs.board[:3], 2: obs.board[:4], 3: obs.board[:5]}
        for st, _, kind, frac in responses(obs.history, v):
            if kind == "f":
                continue
            cr, rr = self.rates(name, st, frac)
            b = B.update_on_response(b, B.strength(boards[st]), kind, cr, rr)
        P = obs.pot
        bet = a.amount - obs.my_bet
        s = B.scores(obs.board)
        mine = s[B.hidx(obs.hole)]
        win = np.where(s > mine, 1.0, np.where(s == mine, 0.5, 0.0))
        cr, _ = self.rates(name, 3, bet / max(1, P))
        wc = b * B.p_continue(b, B.percentile(obs.board), cr)
        ev_bet = (1 - wc.sum()) * P + float((wc * (win * (P + 2 * bet) - bet)).sum())
        ev_check = float((b * win).sum()) * P
        self.last.update(rb_eq_all=round(float((b * win).sum()), 3),
                         rb_eq_cont=round(float((wc * win).sum() / max(wc.sum(), 1e-12)), 3),
                         rb_cont=round(float(wc.sum()), 3), rb_ev_bet=round(ev_bet), rb_ev_check=round(ev_check))
        if ev_bet <= ev_check:
            self.rb_counts["checked"] += 1
            self.last["why"] = "belief check: value bet loses to the hands that continue"
            return Action(CALL)
        return a
