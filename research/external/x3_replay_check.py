"""X3 pre-run check: feed the candidate (`e1b_hu_rb`) the logged L1.1-vs-Slumbot hands exactly as the live client did.

The candidate's opponent model and random stream see the same hands as L1.1's did, so at every decision it must
choose L1.1's logged action, except where its river belief test replaces a value bet with a check. Any other
difference stops the run. Reports how often the test fires and how the online continue rates compare with the
frequencies used offline. Read-only.

    python -m research.external.x3_replay_check results/external/slumbot/l11_seed423.jsonl --seed 423 --hands 20000
"""
from __future__ import annotations

import argparse
import json

from poker.environment.game import observe
from poker.environment.observations import PublicResult
from tournaments.opponents import make

from .slumbot import BB, OPP, incr_for, replay
from .slumbot_replay import tokens


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--hands", type=int, default=10 ** 9)
    ap.add_argument("--out")
    a = ap.parse_args()
    agent = make("e1b_hu_rb", a.seed)
    n_dec = n_same = 0
    flips = []
    for line in open(a.log):
        r = json.loads(line)
        if r["hand"] >= a.hands:
            break
        me, hole, board, action = r["me"], r["hole"], r["board"], r["action"]
        players = [None, None]
        players[me], players[1 - me] = "hero", OPP
        agent.new_hand(me, 2)
        for prefix, tok in tokens(action):
            st, hist = replay(prefix, me, hole, board)
            if st.actor_index != me:
                continue
            obs = observe(st, hole, hist, BB, players)
            mine = incr_for(agent.act(obs), obs)
            n_dec += 1
            if mine == tok:
                n_same += 1
                continue
            why = agent.explain().get("why", "")
            if not (why.startswith("belief check") and tok[0] == "b" and mine == "k"):
                raise SystemExit(f"hand {r['hand']}: candidate {mine!r} != L1.1 {tok!r} ({why})")
            flips.append({"hand": r["hand"], "me": me, "winnings": r["winnings"], **{k: v for k, v in agent.explain().items()
                                                                                    if k.startswith("rb_")}})
        st, hist = replay(action, me, hole, board)
        payoffs = [0, 0]
        payoffs[me], payoffs[1 - me] = r["winnings"], -r["winnings"]
        shown = [None, None]
        if r["bot_hole"] and "f" not in action:
            shown[me], shown[1 - me] = list(hole), list(r["bot_hole"])
        agent.end_hand(PublicResult(payoffs, list(board), shown, hist, 2, BB, players))
    res = {"decisions": n_dec, "identical": n_same, "belief_checks": len(flips), "spots": agent.rb_counts["spots"],
           "online_rates_slumbot": {f"{k[0]}:{k[1]}": [v[0], round(v[1] / max(1, v[0]), 3), round(v[2] / max(1, v[0]), 3)]
                                    for k, v in sorted(agent.resp[OPP].items())}}
    print(json.dumps(res, indent=1))
    if a.out:
        json.dump({**res, "flips": flips}, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
