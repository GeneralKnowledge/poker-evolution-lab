"""F0 adapter parity: our engine_state(obs) vs the Fullhouse engine's own state for the same hand.

Plays hands in our PokerKit game (Fullhouse agents in every seat), then replays each hand's cards and actions
through the vendored Fullhouse engine and compares, decision by decision, the 51 encoded features + legal mask
that the Fullhouse runtime computes from each state. Reports the share of decisions with identical encodings.
"""
import os
import random
import sys

import numpy as np

sys.path.insert(0, ".")
FH = os.environ.get("FULLHOUSE_DIR", "/home/user/ext3/fh")
sys.path.insert(0, FH + "/engine_vendored")


def main(hands=300, seed=4395):
    import eval7
    from engine.game import PokerEngine
    from poker.agents.fullhouse import FullhouseAgent, _bot, engine_state
    from poker.environment.game import play_hand
    from tournaments.runner import deck_for
    mod = _bot()
    from bot.features import encode_state_dict
    eq = mod._DEEP_CFR._equity_tables

    class Rec(FullhouseAgent):
        log = []

        def act(self, obs):
            Rec.log.append((obs.seat, engine_state(obs)))
            return super().act(obs)

    agents = [Rec(seed + i) for i in range(6)]
    n_dec = n_same = n_mask = 0
    diffs = {}
    for h in range(hands):
        Rec.log = []
        rec = play_hand(agents, deck_for(seed, h), rng=random.Random(seed * 7 + h))
        ours = list(Rec.log)
        eng = PokerEngine("p", [f"b{i}" for i in range(6)], dealer_seat=5)
        cards = [eval7.Card(c) for hc in rec.hole for c in hc] + [eval7.Card(c) for c in rec.board]
        eng._build_deck = lambda: None
        eng._deck_cards, eng._deck_idx = cards, 0
        st = eng.start_hand()
        for (seat, our_state), ev in zip(ours, rec.history):
            assert st.get("seat_to_act") == seat == ev.seat, (h, st.get("seat_to_act"), seat, ev.seat)
            fa, ma = encode_state_dict(our_state, eq)
            fb, mb = encode_state_dict(st, eq)
            n_dec += 1
            same = np.allclose(fa, fb, atol=1e-5)
            n_same += same
            n_mask += bool((ma == mb).all())
            if not same:
                for k in np.nonzero(~np.isclose(fa, fb, atol=1e-5))[0]:
                    diffs[int(k)] = diffs.get(int(k), 0) + 1
            p = eng.players[seat]
            if ev.kind == "f":
                raw = {"action": "fold"}
            elif ev.kind == "c":
                raw = {"action": "check"} if st["amount_owed"] == 0 else {"action": "call"}
            elif ev.amount >= p.stack + p.bet_this_street:
                raw = {"action": "all_in"}
            else:
                raw = {"action": "raise", "amount": int(ev.amount)}
            st = eng.apply_action(seat, raw)
            if st.get("type") != "action_request":
                break
    print(f"decisions {n_dec}, identical features {n_same} ({n_same / n_dec:.3%}), identical legal mask "
          f"{n_mask} ({n_mask / n_dec:.3%}); differing feature indices {dict(sorted(diffs.items()))}")


if __name__ == "__main__":
    main()
