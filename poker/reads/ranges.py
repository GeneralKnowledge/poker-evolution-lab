"""Card model: a weighted 1,326-combo range per opponent (M3 stage 4, basic version).

One per-hand policy pi(action | hand strength, situation, player tendencies) does two jobs:
  - the range update is Bayes' rule with pi as the likelihood: w(h) <- w(h) * pi(observed action | h)
  - the action model (actions.py) predicts sum_h w(h) * pi(a | h)
so beliefs about cards and predictions of actions can never disagree.

Hand strength: pre-flop = the combo's starting-hand percentile (heads-up equity order); post-flop = the
combo's made-hand percentile among the live combos on the current board (exact made-hand rank; draws are not
yet valued, which v0 states as a limitation). Exact card removal: combos holding a dead card (the observer's
own cards, the board) have weight 0. Every prediction keeps a floor EPS so no hand is ever impossible.
"""
from __future__ import annotations

import functools
import math

from ..environment.observations import Obs
from ..strategy.cards import DECK, hand_class
from ..strategy.equity import preflop_percentile_table
from ..strategy.fasteval import ID, ev

EPS = 0.01
TAU = 0.08
MISTAKE = 0.02  # every legal action keeps at least this probability for every hand


@functools.lru_cache(maxsize=1)
def combos():
    pct = preflop_percentile_table()
    out = []
    for a in range(52):
        for b in range(a + 1, 52):
            h = (DECK[a], DECK[b])
            out.append((h, pct[hand_class(list(h))]))
    return tuple(out)


@functools.lru_cache(maxsize=4096)
def board_strength(board: tuple, dead: frozenset) -> dict:
    """combo index -> made-hand percentile (1 = strongest) among live combos on this board."""
    b = [ID[c] for c in board]
    ranks = []
    for i, (h, _) in enumerate(combos()):
        if h[0] in dead or h[1] in dead:
            continue
        ranks.append((ev([ID[h[0]], ID[h[1]]] + b), i))
    ranks.sort(reverse=True)  # phevaluator: lower rank = stronger; weakest first
    n = len(ranks)
    return {i: (k + 1) / n for k, (_, i) in enumerate(ranks)}


def _sig(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x / TAU))


def policy(strength: float, street: int, to_call: int, raises_before: int, stats: dict) -> dict:
    """pi(a | hand) over 'f', 'c', 'r' (no 'f' when checking is free)."""
    vpip, pfr, agg, ftb = stats["vpip"], stats["pfr"], stats["agg"], stats["fold_to_bet"]
    if street == 0:
        if to_call == 0:
            pr = _sig(strength - (1 - 0.5 * pfr))
            p = {"c": 1 - pr, "r": pr}
        else:
            pfr_e = pfr * (0.3 ** raises_before)
            vp_e = vpip * (0.6 ** raises_before)
            pr = _sig(strength - (1 - pfr_e))
            play = max(pr, _sig(strength - (1 - vp_e)))
            p = {"f": 1 - play, "c": play - pr, "r": pr}
    elif to_call == 0:
        pb = min(0.95, _sig(strength - (1 - 0.7 * agg)) + (0.25 * agg if strength < 0.35 else 0.0))
        p = {"c": 1 - pb, "r": pb}
    else:
        cont = _sig(strength - ftb)
        pr = cont * _sig(strength - (1 - 0.25 * agg))
        p = {"f": 1 - cont, "c": cont - pr, "r": pr}
    p = {a: max(MISTAKE, v) for a, v in p.items()}
    z = sum(p.values())
    return {a: v / z for a, v in p.items()}


def player_stats(model, name: str) -> dict:
    return {s: model.est(name, s) for s in ("vpip", "pfr", "agg", "fold_to_bet")}


class WeightedRange:
    def __init__(self, dead: set):
        self.w = {i: 1.0 for i, (h, _) in enumerate(combos()) if h[0] not in dead and h[1] not in dead}

    def remove(self, cards) -> None:
        for i in [i for i in self.w if set(combos()[i][0]) & set(cards)]:
            del self.w[i]

    def strengths(self, board: list[str], dead: frozenset) -> dict:
        if len(board) < 3:
            return {i: combos()[i][1] for i in self.w}
        return board_strength(tuple(board), dead)

    def update(self, kind: str, board, dead, street, to_call, raises_before, stats) -> None:
        st = self.strengths(board, dead)
        for i in self.w:
            self.w[i] *= policy(st.get(i, 0.5), street, to_call, raises_before, stats).get(kind, MISTAKE)
        z = sum(self.w.values()) or 1.0
        for i in self.w:
            self.w[i] /= z

    def probs(self) -> dict:
        """Normalised weights with the EPS floor (spread over live combos)."""
        n = len(self.w)
        z = sum(self.w.values()) or 1.0
        return {i: (1 - EPS) * v / z + EPS / n for i, v in self.w.items()}

    def prob_of(self, hole) -> float:
        p = self.probs()
        key = next((i for i in p if set(combos()[i][0]) == set(hole)), None)
        return p.get(key, 0.0)


def ranges_for(obs: Obs, model) -> dict[int, WeightedRange]:
    """Replay this hand's public actions from the observer's seat; one range per opponent still in the hand."""
    mine = set(obs.hole)
    out = {s: WeightedRange(mine) for s in range(obs.n_players) if s != obs.seat}
    raises = {0: 0, 1: 0, 2: 0, 3: 0}
    for e in obs.history:
        board = obs.board[: (0 if e.street == 0 else 2 + e.street)]
        dead = frozenset(mine | set(board))
        r = out.get(e.seat)
        if r is not None and e.kind != "f":
            r.remove(board)
            r.update(e.kind, board, dead, e.street, e.to_call, raises[e.street],
                     player_stats(model, obs.players[e.seat]))
        if e.kind == "r":
            raises[e.street] += 1
    for s, r in out.items():
        r.remove(obs.board)
    return {s: r for s, r in out.items() if obs.active[s]}
