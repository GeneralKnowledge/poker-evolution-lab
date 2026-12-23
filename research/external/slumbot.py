"""Play a frozen agent (default L1.1) heads-up against Slumbot over its public HTTP API.

Slumbot (slumbot.com, ACPC 2018 heads-up winner) plays heads-up no-limit hold'em, 200 bb deep, blinds 50/100,
every hand starting from 20,000 chips each (no carry-over). This is a measurement only: the agent is the
frozen reference, unchanged. It sees a cash-game observation (tournament=None), so L1.1's ICM shove-call
correction is inactive and it plays as L1.0 would in a cash game; its opponent model learns from every
finished hand exactly as it does at our own tables (screen name "slumbot").

Slumbot action grammar: k check, c call, f fold, bN bet/raise TO N chips on the current street, '/' between
streets. client_pos 0 = big blind, 1 = small blind / button. PokerKit heads-up: seat 0 = big blind, seat 1 =
button (small blind, first to act pre-flop), so our seat = client_pos. Every decision is rebuilt from the
action string on a real PokerKit state (opponent's cards unknown, '????'), so legality is PokerKit's.

Each finished hand is one JSON line: cards, action, winnings, and an all-in-adjusted value (a hand that was all in
before the river with both hands shown is scored at its exact equity share of the pot). Slumbot's strategy is not
known to us, so full AIVAT is not possible; all-in adjustment is the variance reduction used.

    .venv/bin/python -m research.external.slumbot --hands 500 --out results/external/slumbot/run1.jsonl
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import random
import sys
import time
import urllib.error
import urllib.request
import warnings

from pokerkit import Mode, NoLimitTexasHoldem

from poker.environment.actions import CALL, FOLD, RAISE
from poker.environment.game import AUTOMATIONS, _board, observe
from poker.environment.observations import Event, PublicResult
from poker.reference import provenance
from tournaments.opponents import make

HOST = "https://slumbot.com"
STACK, SB, BB = 20000, 50, 100
OPP = "slumbot"


def post(path: str, body: dict, retries: int = 5) -> dict:
    data = json.dumps(body).encode()
    for k in range(retries):
        try:
            req = urllib.request.Request(HOST + path, data=data, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                out = json.loads(r.read().decode())
            if "error_msg" in out:
                raise RuntimeError(f"slumbot error: {out['error_msg']}")
            return out
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if k == retries - 1:
                raise
            time.sleep(2 ** k)
            print(f"retry {path}: {e}", file=sys.stderr)
    raise RuntimeError("unreachable")


def new_state():
    return NoLimitTexasHoldem.create_state(AUTOMATIONS, True, 0, (SB, BB), BB, (STACK, STACK), 2,
                                           mode=Mode.CASH_GAME)


def replay(action: str, me: int, hole: list[str], board: list[str]):
    """PokerKit state + our event history after Slumbot's action string (opponent cards unknown)."""
    st = new_state()
    for s in range(2):
        st.deal_hole("".join(hole) if s == me else "????")
    history: list[Event] = []
    shown = 0  # board cards dealt so far
    i = 0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")

        def deal_pending():
            nonlocal shown
            while st.status and (st.can_burn_card() or st.can_deal_board() or st.can_select_runout_count()):
                if st.can_select_runout_count():
                    st.select_runout_count(1)
                elif st.can_burn_card():
                    st.burn_card("??")
                else:
                    k = 3 if st.street_index == 1 else 1
                    if shown + k > len(board):
                        return False  # board not known yet (only at hand end, or never after a fold)
                    st.deal_board("".join(board[shown:shown + k]))
                    shown += k
            return True

        while i < len(action):
            c = action[i]
            if c == "/":
                i += 1
                deal_pending()
                continue
            if not deal_pending():
                raise ValueError(f"board missing at {i} in {action!r}")
            seat, pot, to_call, street = st.actor_index, st.total_pot_amount, st.checking_or_calling_amount, \
                st.street_index
            if c in "kc":
                st.check_or_call()
                history.append(Event(street, seat, CALL, to_call, pot, to_call))
                i += 1
            elif c == "f":
                st.fold()
                history.append(Event(street, seat, FOLD, 0, pot, to_call))
                i += 1
            elif c == "b":
                j = i + 1
                while j < len(action) and action[j].isdigit():
                    j += 1
                amt = int(action[i + 1:j])
                st.complete_bet_or_raise_to(amt)
                history.append(Event(street, seat, RAISE, amt, pot, to_call))
                i = j
            else:
                raise ValueError(f"bad action char {c!r} in {action!r}")
        deal_pending()
    return st, history


def incr_for(act, obs) -> str:
    if act.kind == FOLD and obs.can_fold:
        return "f"
    if act.kind == RAISE and obs.can_raise:
        return f"b{max(obs.min_raise_to, min(obs.max_raise_to, int(act.amount)))}"
    return "k" if obs.to_call == 0 else "c"


def allin_adjust(rec: dict, rng: random.Random) -> float:
    """Winnings with all-in luck removed when both hands went to showdown all in before the river."""
    w = rec["winnings"]
    if not rec.get("bot_hole"):
        return float(w)
    action = rec["action"]
    at = allin_point(action, rec["me"], rec["hole"], rec["bot_hole"], rec["board"])
    if at is None:
        return float(w)
    board_at, pot, invested = at
    if len(board_at) >= 5:
        return float(w)
    holes = [None, None]
    holes[rec["me"]], holes[1 - rec["me"]] = rec["hole"], rec["bot_hole"]
    eq = exact_equity(holes, board_at)
    return eq[rec["me"]] * pot - invested


def allin_point(action, me, hole, bot_hole, board):
    """(board when all betting closed, pot, our investment) if the hand went all in before the river."""
    st = new_state()
    for s in range(2):
        st.deal_hole("".join(hole) if s == me else "".join(bot_hole))
    shown, i = 0, 0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        while st.status:
            if st.can_select_runout_count():
                st.select_runout_count(1)
                continue
            if st.can_burn_card():
                st.burn_card("??")
                continue
            if st.can_deal_board():
                if all(x == 0 for x in st.stacks):
                    return list(board[:shown]), st.total_pot_amount, STACK - st.stacks[me]
                k = 3 if st.street_index == 1 else 1
                st.deal_board("".join(board[shown:shown + k]))
                shown += k
                continue
            if i >= len(action):
                break
            c = action[i]
            if c == "/":
                i += 1
            elif c in "kc":
                st.check_or_call(); i += 1
            elif c == "f":
                st.fold(); i += 1
            else:
                j = i + 1
                while j < len(action) and action[j].isdigit():
                    j += 1
                st.complete_bet_or_raise_to(int(action[i + 1:j])); i = j
    return None


def exact_equity(holes, board) -> list[float]:
    from phevaluator import evaluate_cards
    dead = set(board) | {c for h in holes for c in h}
    deck = [r + s for r in "23456789TJQKA" for s in "cdhs" if r + s not in dead]
    share = [0.0, 0.0]
    n = 0
    for run in itertools.combinations(deck, 5 - len(board)):
        b = list(board) + list(run)
        a, c = evaluate_cards(*holes[0], *b), evaluate_cards(*holes[1], *b)
        if a < c:
            share[0] += 1
        elif c < a:
            share[1] += 1
        else:
            share[0] += .5; share[1] += .5
        n += 1
    return [x / n for x in share]


def play(agent, n_hands: int, out_path: str, pace: float, token: str | None, seed: int):
    rng = random.Random(seed)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    done = sum(1 for _ in open(out_path)) if os.path.exists(out_path) else 0
    f = open(out_path, "a")
    last = 0.0

    def call(path, body):
        nonlocal last
        wait = pace - (time.time() - last)
        if wait > 0:
            time.sleep(wait)
        last = time.time()
        return post(path, body)

    tot = adj_tot = 0.0
    for h in range(done, n_hands):
        r = call("/slumbot/api/new_hand", {"token": token} if token else {})
        token = r.get("token", token)
        me = r["client_pos"]
        hole = r["hole_cards"]
        players = [None, None]
        players[me], players[1 - me] = "hero", OPP
        agent.new_hand(me, 2)
        decisions = 0
        while r.get("winnings") is None:
            st, hist = replay(r["action"], me, hole, r.get("board", []))
            if st.actor_index != me:
                raise RuntimeError(f"not our turn: {r}")
            obs = observe(st, hole, hist, BB, players)
            act = agent.act(obs)
            r = call("/slumbot/api/act", {"token": token, "incr": incr_for(act, obs)})
            token = r.get("token", token)
            decisions += 1
        bot_hole = r.get("bot_hole_cards")
        rec = {"hand": h, "me": me, "hole": hole, "bot_hole": bot_hole, "board": r.get("board", []),
               "action": r["action"], "winnings": r["winnings"], "decisions": decisions,
               "baseline_winnings": r.get("baseline_winnings"), "session": r.get("session_total")}
        rec["allin_adj"] = allin_adjust(rec, rng)
        # the agent learns from the finished hand exactly as at our tables
        st, hist = replay(r["action"], me, hole, rec["board"]) if r["action"] else (None, [])
        payoffs = [0, 0]
        payoffs[me], payoffs[1 - me] = r["winnings"], -r["winnings"]
        shown = [None, None]
        if bot_hole and "f" not in r["action"]:
            shown[me], shown[1 - me] = list(hole), list(bot_hole)
        agent.end_hand(PublicResult(payoffs, list(rec["board"]), shown, hist, 2, BB, players))
        f.write(json.dumps(rec) + "\n")
        f.flush()
        tot += rec["winnings"]; adj_tot += rec["allin_adj"]
        if (h + 1) % 50 == 0:
            n = h + 1 - done
            print(f"{h + 1} hands: {tot / n / BB * 100:+.1f} bb/100 raw, {adj_tot / n / BB * 100:+.1f} all-in adj",
                  flush=True)
    return token


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", default="e1b_hu_sc")
    ap.add_argument("--hands", type=int, default=200)
    ap.add_argument("--out", required=True)
    ap.add_argument("--pace", type=float, default=0.25, help="seconds between requests (be polite)")
    ap.add_argument("--seed", type=int, default=420)
    a = ap.parse_args()
    agent = make(a.agent, a.seed)
    meta = a.out + ".meta.json"
    if not os.path.exists(meta):
        json.dump({"agent": a.agent, "seed": a.seed, "provenance": provenance(a.agent), "host": HOST,
                   "format": "HU NLHE 200bb, 50/100, cash (tournament=None)"}, open(meta, "w"), indent=1)
    play(agent, a.hands, a.out, a.pace, None, a.seed)


if __name__ == "__main__":
    main()
