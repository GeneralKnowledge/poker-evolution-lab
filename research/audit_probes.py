"""Engine audit probes (docs/engine_audit_2026-12-21.md). Exploratory, monitor seeds 4590/4591.

hu    : heads-up, which seat E1-A thinks it is in and how often it folds its first preflop action
sizes : post-flop bet size vs reason for E1-A at a six-max table (is size a tell?)
"""
import argparse
import sys
from collections import Counter, defaultdict

sys.path.insert(0, ".")
from poker.environment.game import play_hand  # noqa: E402
from tournaments.opponents import make  # noqa: E402
from tournaments.runner import deck_for  # noqa: E402


def hu(hands=400, seed=4590):
    a, b = make("mathematical", 1), make("mathematical", 2)
    log = []
    for tag, ag in (("A", a), ("B", b)):
        f = ag.act

        def act(obs, f=f, ag=ag):
            r = f(obs)
            if obs.street == 0 and not [e for e in obs.history if e.seat == obs.seat]:
                log.append((obs.seat, r.kind, ag.last.get("pos")))
            return r
        ag.act = act
    for h in range(hands):
        order, names = ([a, b], ["X", "Y"]) if h % 2 == 0 else ([b, a], ["Y", "X"])
        play_hand(order, deck_for(seed, h), players=names)
    return Counter(log)


def sizes(hands=3000, seed=4591):
    specs = ["mathematical", "style:tight", "style:aggressive", "style:positional", "style:adaptive", "balanced"]
    ags = [make(s, 100 + i) for i, s in enumerate(specs)]
    e, f, rec = ags[0], ags[0].act, defaultdict(Counter)

    def act(obs):
        r = f(obs)
        if obs.street > 0 and r.kind == "r" and obs.to_call == 0:
            rec[round((r.amount - obs.my_bet) / max(obs.pot, 1), 1)][e.last.get("why")] += 1
        return r
    e.act = act
    names = [f"P{i}" for i in range(6)]
    for h in range(hands):
        k = h % 6
        order = [(i + k) % 6 for i in range(6)]
        play_hand([ags[i] for i in order], deck_for(seed, h), players=[names[i] for i in order])
    return rec


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("probe", choices=["hu", "sizes"])
    a = ap.parse_args()
    out = hu() if a.probe == "hu" else sizes()
    for k, v in sorted(out.items(), key=str):
        print(k, dict(v) if isinstance(v, Counter) else v)
