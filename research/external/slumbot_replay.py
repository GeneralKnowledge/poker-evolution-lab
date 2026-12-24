"""Rebuild what L1.1 believed at every decision of a logged Slumbot match (read-only diagnostic).

The live client (`slumbot.py`) made one agent, fed it every decision and every finished hand in order. This replays
the same calls in the same order on a fresh agent with the same seed, so the agent's opponent model and its random
stream are in the same state at every decision: the replayed action must equal the logged one (checked; a mismatch
stops the run). At each of L1.1's decisions it records the observation, the action, `agent.explain()` (equity,
price, ranges, reason) and, for the diagnosis, Slumbot's actual hand (always revealed by the API).

    .venv/bin/python -m research.external.slumbot_replay results/external/slumbot/l11_seed423.jsonl \
        --seed 423 --out results/external/slumbot/decisions_423.jsonl.gz
"""
from __future__ import annotations

import argparse
import gzip
import json

from poker.environment.game import observe
from poker.environment.observations import PublicResult
from tournaments.opponents import make

from .slumbot import BB, OPP, incr_for, replay


def tokens(action: str):
    """(prefix before the token, token) for every action token of a Slumbot action string."""
    i = 0
    while i < len(action):
        c = action[i]
        if c == "/":
            i += 1
            continue
        j = i + 1
        if c == "b":
            while j < len(action) and action[j].isdigit():
                j += 1
        yield action[:i], action[i:j]
        i = j


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--agent", default="e1b_hu_sc")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    agent = make(a.agent, a.seed)
    out = gzip.open(a.out, "wt")
    n_dec = 0
    for line in open(a.log):
        r = json.loads(line)
        me, hole, board, action = r["me"], r["hole"], r["board"], r["action"]
        players = [None, None]
        players[me], players[1 - me] = "hero", OPP
        agent.new_hand(me, 2)
        k = 0
        for prefix, tok in tokens(action):
            st, hist = replay(prefix, me, hole, board)
            if st.actor_index != me:
                continue
            obs = observe(st, hole, hist, BB, players)
            act = agent.act(obs)
            mine = incr_for(act, obs)
            if mine != tok:
                raise SystemExit(f"hand {r['hand']} decision {k}: replay {mine!r} != logged {tok!r} ({action})")
            out.write(json.dumps({
                "hand": r["hand"], "k": k, "me": me, "street": obs.street, "hole": hole, "board": obs.board,
                "bot_hole": r["bot_hole"], "pot": obs.pot, "to_call": obs.to_call, "my_bet": obs.my_bet,
                "my_stack": obs.my_stack, "opp_stack": obs.stacks[1 - me], "action": tok, "prefix": prefix,
                "explain": agent.explain(), "hand_winnings": r["winnings"], "hand_allin_adj": r["allin_adj"],
                "final_action": action}) + "\n")
            k += 1
            n_dec += 1
        st, hist = replay(action, me, hole, board)
        payoffs = [0, 0]
        payoffs[me], payoffs[1 - me] = r["winnings"], -r["winnings"]
        shown = [None, None]
        if r["bot_hole"] and "f" not in action:
            shown[me], shown[1 - me] = list(hole), list(r["bot_hole"])
        agent.end_hand(PublicResult(payoffs, list(board), shown, hist, 2, BB, players))
        if (r["hand"] + 1) % 2000 == 0:
            print(r["hand"] + 1, "hands", n_dec, "decisions, all match", flush=True)
    out.close()
    print("done", n_dec, "decisions, all match the live actions")


if __name__ == "__main__":
    main()
