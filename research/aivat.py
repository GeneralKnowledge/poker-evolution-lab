"""RP1: variance reduction for Sit & Go payout estimates (all-in expectation and chance-node AIVAT).

Estimators of an entrant's tournament payout, all unbiased (every correction has expectation zero):

  raw      the realised payout (buy-ins)
  allin    raw minus, at every all-in runout (no actions left, board cards still to come, 2+ players in),
           V(actual runout) - mean_k V(alternative runout k), where V = tournament equity at the end of the hand
           (busted players paid their place, the rest by ICM)
  board    allin minus, at every board deal that is followed by more betting,
           W(actual cards) - mean_k W(alternative cards k)
  deal     board minus, at every hole-card deal, W(actual holes) - mean_k W(alternative holes k)

W is a heuristic value of a mid-hand state: each player's stack behind plus their showdown share of everything
invested so far (folded players get 0), put through ICM. Unbiasedness never depends on V or W being accurate:
the actual cards are a uniform draw from the cards not yet dealt (holes of every player, board and burns all
condition the draw), and each alternative is an independent draw from the same set, so actual and alternative
values have the same distribution given the state. A poor W only wastes variance reduction.

This is AIVAT's chance-node part (Burch et al. 2018). Its action-node part needs each agent's action
probabilities, which our agents do not expose; it is not implemented.

Everything is computed from a stored history (scoring side; all cards known), so it can be applied to any
existing SNG run. Alternatives use a fixed RNG stream per hand ("aivat/1"), so results are reproducible.
"""
from __future__ import annotations

import copy
import gzip
import json
import random
import warnings

from pokerkit import Mode, NoLimitTexasHoldem

from poker.environment.game import AUTOMATIONS
from poker.strategy.cards import DECK
from poker.strategy.fasteval import ID, ev
from poker.strategy.icm import icm
from sng.config import SNGConfig
from sng.engine import derive

PARAMS = {"k_deal": 8, "k_board": 8, "k_allin": 24, "samples": 40}  # frozen before any variance was measured
KINDS = ("allin", "board", "deal")
SCALE = 1000  # icm() works on integer stacks; expected stacks are fractional


def end_equity(start, payoffs, prizes, next_place):
    """Tournament equity of each table index after the hand (busted players placed by start stack)."""
    m = len(start)
    final = [start[i] + payoffs[i] for i in range(m)]
    out = [0.0] * m
    busted = [i for i in range(m) if final[i] == 0]
    place = next_place
    for st_val in sorted({start[i] for i in busted}):
        group = [i for i in busted if start[i] == st_val]
        places = list(range(place - len(group) + 1, place + 1))
        for i in group:
            out[i] = sum(prizes[p - 1] for p in places) / len(places)
        place -= len(group)
    alive = [i for i in range(m) if final[i] > 0]
    eq = icm([final[i] for i in alive], prizes)
    for j, i in enumerate(alive):
        out[i] = eq[j]
    return out


def shares(holes, live, board, unknown, samples, rng):
    """Showdown pot share of each live index; board completed from `unknown` (exact when 1 card is missing)."""
    need = 5 - len(board)
    hi = {i: [ID[c] for c in holes[i]] for i in live}
    bi = [ID[c] for c in board]
    out = {i: 0.0 for i in live}
    if need == 0:
        runs = [[]]
    elif need == 1:
        runs = [[ID[c]] for c in unknown]
    else:
        ui = [ID[c] for c in unknown]
        runs = [rng.sample(ui, need) for _ in range(samples)]
    for r in runs:
        full = bi + r
        sc = {i: ev(full + hi[i]) for i in live}
        best = min(sc.values())
        win = [i for i, s in sc.items() if s == best]
        for i in win:
            out[i] += 1.0 / len(win)
    return {i: v / len(runs) for i, v in out.items()}


def heuristic_value(start, behind, live, holes, board, unknown, prizes, samples, rng):
    """W: ICM of (stack behind + showdown share of all chips invested so far)."""
    invested = sum(start) - sum(behind)
    sh = shares(holes, live, board, unknown, samples, rng) if len(live) > 1 else {live[0]: 1.0}
    exp = [behind[i] + sh.get(i, 0.0) * invested for i in range(len(start))]
    return icm([round(SCALE * x) for x in exp], prizes)


def new_state(hd):
    m = len(hd["seats"])
    return NoLimitTexasHoldem.create_state(AUTOMATIONS, True, hd["ante"], (hd["sb"], hd["bb"]), hd["bb"],
                                           tuple(hd["stacks"]), m, mode=Mode.TOURNAMENT)


def finish(st, cards):
    """Deal the rest of the hand from `cards` (burns and board in deck order); no actions may remain."""
    cards = list(cards)
    while st.status:
        if st.can_burn_card():
            st.burn_card(cards.pop(0))
        elif st.can_deal_board():
            k = 3 if st.street_index == 1 else 1
            st.deal_board("".join(cards[:k]))
            cards = cards[k:]
        else:
            raise AssertionError("an action is needed during a runout")
    return list(st.payoffs)


def hand_corrections(hd, prizes, next_place, rng, params=PARAMS):
    """Per table index: {'allin': c, 'board': c, 'deal': c}; also checks the replay reproduces the payoffs."""
    m = len(hd["seats"])
    start = list(hd["stacks"])
    corr = [{k: 0.0 for k in KINDS} for _ in range(m)]
    holes = [list(h) for h in hd["hole"]]
    burns, board = list(hd["burns"]), list(hd["board"])
    acts = [tuple(a) for a in hd["actions"]]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        st = new_state(hd)
        for h in holes:
            st.deal_hole("".join(h))
        # hole-card deal
        known = {c for h in holes for c in h}
        rest = [c for c in DECK]
        behind = list(st.stacks)
        live = list(range(m))
        a = heuristic_value(start, behind, live, holes, [], [c for c in DECK if c not in known], prizes,
                            params["samples"], rng)
        alts = []
        for _ in range(params["k_deal"]):
            draw = rng.sample(rest, 2 * m)
            hh = [draw[2 * i: 2 * i + 2] for i in range(m)]
            un = [c for c in DECK if c not in set(draw)]
            alts.append(heuristic_value(start, behind, live, hh, [], un, prizes, params["samples"], rng))
        for i in range(m):
            corr[i]["deal"] = a[i] - sum(x[i] for x in alts) / len(alts)
        dealt_board, dealt_burns = [], []
        while st.status:
            if st.can_burn_card():
                c = burns.pop(0)
                st.burn_card(c)
                dealt_burns.append(c)
                continue
            if st.can_deal_board():
                live = [i for i in range(m) if st.statuses[i]]
                known = {c for h in holes for c in h} | set(dealt_board) | set(dealt_burns)
                unknown = [c for c in DECK if c not in known]
                if not acts and len(live) > 1:  # all-in runout: everything left is chance
                    need_board = len(board)
                    need_burns = len(burns)
                    actual_rest = []
                    bb, bu = list(board), list(burns)
                    # rebuild deck order of the remaining burns/board as PokerKit asks for them
                    sim = copy.deepcopy(st)
                    order = []
                    while sim.status:
                        if sim.can_burn_card():
                            c = bu.pop(0)
                            sim.burn_card(c)
                            order.append(c)
                        elif sim.can_deal_board():
                            k = 3 if sim.street_index == 1 else 1
                            sim.deal_board("".join(bb[:k]))
                            order += bb[:k]
                            bb = bb[k:]
                        else:
                            raise AssertionError("action during runout")
                    v_act = end_equity(start, list(sim.payoffs), prizes, next_place)
                    vals = []
                    for _ in range(params["k_allin"]):
                        draw = rng.sample(unknown, len(order))
                        pay = finish(copy.deepcopy(st), draw)
                        vals.append(end_equity(start, pay, prizes, next_place))
                    for i in range(m):
                        corr[i]["allin"] = v_act[i] - sum(x[i] for x in vals) / len(vals)
                    actual_rest = order
                    assert need_board + need_burns == len(actual_rest)
                    payoffs = finish(st, actual_rest)
                    board, burns = [], []
                    break
                k = 3 if st.street_index == 1 else 1
                actual = board[:k]
                behind = list(st.stacks)
                if len(live) > 1:
                    w = heuristic_value(start, behind, live, holes, dealt_board + actual,
                                        [c for c in unknown if c not in actual], prizes, params["samples"], rng)
                    alts = []
                    for _ in range(params["k_board"]):
                        draw = rng.sample(unknown, k)
                        alts.append(heuristic_value(start, behind, live, holes, dealt_board + draw,
                                                    [c for c in unknown if c not in draw], prizes,
                                                    params["samples"], rng))
                    for i in range(m):
                        corr[i]["board"] += w[i] - sum(x[i] for x in alts) / len(alts)
                st.deal_board("".join(actual))
                dealt_board += actual
                board = board[k:]
                continue
            street, i, kind, amt = acts.pop(0)
            if kind == "f":
                st.fold()
            elif kind == "r":
                st.complete_bet_or_raise_to(amt)
            else:
                st.check_or_call()
        payoffs = list(st.payoffs)
    if payoffs != list(hd["payoffs"]):
        raise AssertionError(f"replay payoffs {payoffs} != recorded {hd['payoffs']}")
    return corr


def tournament_corrections(hist, params=PARAMS):
    """Per entrant: {'payout': realised, 'allin': sum, 'board': sum, 'deal': sum} (buy-ins)."""
    cfg = SNGConfig.from_dict(hist["config"])
    prizes = cfg.prizes()
    n = cfg.entrants
    out = [{"payout": hist["payout"][e] / cfg.buy_in, **{k: 0.0 for k in KINDS}} for e in range(n)]
    next_place = n
    for hd in hist["hands"]:
        rng = random.Random(derive("aivat/1", hist["seed"], hist["t"], hist["rotation"], hd["h"]))
        c = hand_corrections(hd, prizes, next_place, rng, params)
        for i, e in enumerate(hd["entrants"]):
            for k in KINDS:
                out[e][k] += c[i][k] / cfg.buy_in
        next_place -= len(hd["busted"])
    return out


def estimates(row: dict) -> dict:
    """The four estimators of one entrant's payout from its correction sums."""
    raw = row["payout"]
    e1 = raw - row["allin"]
    e2 = e1 - row["board"]
    return {"raw": raw, "allin": e1, "board": e2, "deal": e2 - row["deal"]}


def file_corrections(path: str, params=PARAMS) -> list:
    """[(t, rotation, per-entrant rows)] for every tournament in a history file."""
    out = []
    with gzip.open(path, "rt") as f:
        for line in f:
            h = json.loads(line)
            out.append((h["t"], h["rotation"], tournament_corrections(h, params)))
    return out
