"""Rebuild every decision of a tournament history as the agent saw it (Level 1 step 2A).

For each hand, PokerKit is replayed from the record alone (no agents). At every decision the observation is
rebuilt with the same function the game uses (`poker.environment.game.observe`), turned into a situation
object, and checked against PokerKit's state. This is the audit path: any decision in any stored history can
be reconstructed and inspected after the fact.

    python -m sng.situations HISTORY.jsonl.gz [--t T --rotation R --hand H] [--summary]
"""
from __future__ import annotations

import argparse
import gzip
import json
import warnings
from collections import Counter

from pokerkit import Mode, NoLimitTexasHoldem

from poker.environment.game import AUTOMATIONS, observe
from poker.environment.observations import Event
from poker.situation import SituationError, as_record, build, verify

from .config import SNGConfig


def _context(cfg: SNGConfig, hd: dict, total: int) -> dict:
    h, m = hd["h"], len(hd["seats"])
    prizes = cfg.prizes()
    nl = cfg.level(h + cfg.hands_per_level - h % cfg.hands_per_level)
    return {"entrants": cfg.entrants, "left": m, "prizes": list(prizes), "paid": sum(1 for p in prizes if p > 0),
            "buy_in": cfg.buy_in, "level": h // cfg.hands_per_level, "hand_no": h,
            "hands_per_level": cfg.hands_per_level, "hands_left_in_level": cfg.hands_per_level - h % cfg.hands_per_level,
            "next_level": [nl.sb, nl.bb, nl.ante], "total_chips": total}


def hand_decisions(hd: dict, cfg: SNGConfig, names: list[str]):
    """Yield (decision index, obs, situation) for one recorded hand; SituationError on any disagreement."""
    m = len(hd["seats"])
    total = cfg.stack * cfg.entrants
    st = NoLimitTexasHoldem.create_state(AUTOMATIONS, True, hd["ante"], (hd["sb"], hd["bb"]), hd["bb"],
                                         tuple(hd["stacks"]), m, mode=Mode.TOURNAMENT)
    burns, board = list(hd["burns"]), list(hd["board"])
    acts = [tuple(a) for a in hd["actions"]]
    players = [names[e] for e in hd["entrants"]]
    ctx = _context(cfg, hd, total)
    history: list[Event] = []
    k = 0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for hole in hd["hole"]:
            st.deal_hole("".join(hole))
        while st.status:
            if st.can_burn_card():
                st.burn_card(burns.pop(0))
                continue
            if st.can_deal_board():
                n = 3 if st.street_index == 1 else 1
                st.deal_board("".join(board[:n]))
                board = board[n:]
                continue
            i = st.actor_index
            obs = observe(st, hd["hole"][i], history, hd["bb"], players, tournament=True, sb=hd["sb"],
                          ante=hd["ante"], blinds_paid=hd["blinds"], antes_paid=hd["antes"], start=hd["stacks"],
                          context=ctx)
            sit = build(obs)
            verify(sit, st)
            yield k, obs, sit
            k += 1
            street, seat, kind, amt = acts.pop(0)
            if seat != i:
                raise SituationError("actor", f"record says seat {seat}, PokerKit says {i}")
            pot, to_call = st.total_pot_amount, st.checking_or_calling_amount
            if kind == "f":
                st.fold()
            elif kind == "r":
                st.complete_bet_or_raise_to(amt)
            else:
                st.check_or_call()
            history.append(Event(street, seat, kind, amt if kind != "c" else to_call, pot, to_call))


def history_decisions(hist: dict):
    """Yield (hand_no, decision index, entrant, obs, situation) over a whole tournament."""
    cfg = SNGConfig.from_dict(hist["config"])
    for hd in hist["hands"]:
        for k, obs, sit in hand_decisions(hd, cfg, hist["names"]):
            yield hd["h"], k, hd["entrants"][sit.seat], obs, sit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("history")
    ap.add_argument("--t", type=int)
    ap.add_argument("--rotation", type=int)
    ap.add_argument("--hand", type=int)
    ap.add_argument("--summary", action="store_true", help="count decisions and errors only")
    a = ap.parse_args()
    n, errors, bands = 0, Counter(), Counter()
    with gzip.open(a.history, "rt") as f:
        for line in f:
            hist = json.loads(line)
            if a.t is not None and hist["t"] != a.t or a.rotation is not None and hist["rotation"] != a.rotation:
                continue
            try:
                for h, k, e, _obs, sit in history_decisions(hist):
                    n += 1
                    bands[(sit.street == 0, sit.band)] += 1
                    if not a.summary and (a.hand is None or h == a.hand):
                        print(json.dumps({"t": hist["t"], "rotation": hist["rotation"], "hand": h, "decision": k,
                                          "entrant": e, "situation": as_record(sit)}))
            except SituationError as err:
                errors[err.kind] += 1
                print(json.dumps({"t": hist["t"], "rotation": hist["rotation"], "error": str(err)}))
    print(json.dumps({"decisions": n, "errors": dict(errors)}))


if __name__ == "__main__":
    main()
