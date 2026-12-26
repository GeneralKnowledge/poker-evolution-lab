"""Same-decision comparison of two W4 oracles: play with one (the driver) and, at each of its oracle decisions,
also compute the other's posterior equity on the identical state. Diagnostic only (dev seeds).

usage: python research/w4_dual_check.py SEED TOURNAMENTS FIELD OUT.jsonl
"""
import json
import random
import sys

sys.path.insert(0, ".")
from poker.agents import w4_fair  # noqa: E402
from poker.agents.w4_bank import FairOracleV2, PopulationOracleV2  # noqa: E402
from poker.strategy.equity import showdown_equity  # noqa: E402
from research.w1_play import W1_FIELDS  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import play_tournament  # noqa: E402
from sng.runner import seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402


class Dual(FairOracleV2):
    def __init__(self, seed, field, out):
        super().__init__(seed)
        self.other = PopulationOracleV2(seed + 1, population=field)
        self.out = out

    def _posterior_equity(self, obs):
        eq, posts = super()._posterior_equity(obs)
        o = self.other
        o.rec, o.snap, o._cache, o._n_players = self.rec, {}, {}, self._n_players
        eq2, _ = o._posterior_equity(obs)
        holes = w4_fair._frame_local("holes")
        live = [holes[s] if (s == obs.seat or obs.active[s]) else None for s in range(obs.n_players)]
        eq_true = showdown_equity(live, list(obs.board), 300, random.Random(1))[obs.seat]
        self.out.write(json.dumps({"eq_fair2": eq, "eq_pop2": eq2, "eq_true": eq_true, "to_call": obs.to_call,
                                   "pot": obs.pot, "street": obs.street,
                                   "steps": {str(s): [w for _, w in self.rec.get(s, [])] for s in posts}}) + "\n")
        return eq, posts


if __name__ == "__main__":
    seed, n, field, path = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4]
    with open(path, "w") as out:
        for t in range(n):
            a = Dual(seed * 1000 + t, field, out)
            agents = [a] + [make(s, seed * 100 + 10 * t + i) for i, s in enumerate(W1_FIELDS[field])]
            play_tournament(agents, seating_for(t % 6, 6), PRESETS["standard"], seed, t, t % 6)
            out.flush()
