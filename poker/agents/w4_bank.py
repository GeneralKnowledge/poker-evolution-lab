"""W4 ladder, rung 2: the bank-selected oracle (see BankOracleAgent). Kept apart from w4_fair.py so the frozen
fair and population oracles stay byte-identical."""
from __future__ import annotations

import copy
import json
import math
import os
import random
import tempfile
import time

from .w4_fair import COMBOS, FairOracleAgent, PopulationOracleAgent, _reseed, _shared_memo


class BankOracleAgent(PopulationOracleAgent):
    """W4 ladder, rung 2: the bank-selected oracle.

    Knows a BANK of programs (every distinct program of the ten W1 fields, 21 in all, each a fresh instance) but
    not which field it is in nor which program any player runs. It names the program per player from that
    player's own public behaviour in earlier hands of this tournament:

        log pi_k(player) += log  mean_{h in H} L_k(actions this hand | h)      after every hand the player acted in

    where H is the hand the player showed at showdown if it showed one, else `samples` hands drawn uniformly from
    the combos not blocked by public cards (the board, cards shown at showdown, and my own hole), and L_k is the
    fair oracle's replay likelihood (tremble eps) under a fresh instance of program k. Players are told apart by
    their public table name only; the prior over the bank is uniform.

    At a decision the opponent's likelihood is the posterior mixture sum_k pi_k L_k(h) over the bank programs with
    pi_k >= `floor` (at most `top`, renormalised), computed exactly as the population oracle does. Everything else
    (replays, pre-flop classes, tremble, joint with blockers, L1.1's rules) is unchanged.
    """
    name = "w4bank"

    def __init__(self, seed: int = 0, node: str = "post_facing", samples: int = 12, top: int = 4,
                 floor: float = 0.02, **kw):
        FairOracleAgent.__init__(self, seed, node=node, **kw)
        from research.w1_play import W1_FIELDS
        from tournaments.opponents import make
        specs = sorted({sp for f in W1_FIELDS.values() for sp in f})
        prng = random.Random(seed * 104729 + 11)
        self.bank = [(sp, make(sp, prng.randrange(2**31))) for sp in specs]
        self.samples, self.top, self.floor = samples, top, floor
        self.logpost = {}       # public player name -> log weight per bank program
        self.ident_seconds = 0.0
        self._my_hole = None
        self._players = None

    def new_hand(self, seat, n):
        self._seat, self._my_hole = seat, None
        super().new_hand(seat, n)

    def _post(self, name):
        lp = self.logpost.get(name)
        if lp is None:
            return [1.0 / len(self.bank)] * len(self.bank)
        m = max(lp)
        w = [math.exp(x - m) for x in lp]
        t = sum(w)
        return [x / t for x in w]

    def _members_for(self, name):
        p = self._post(name)
        order = sorted(range(len(p)), key=lambda k: -p[k])
        keep = [k for k in order[:self.top] if p[k] >= self.floor] or order[:1]
        t = sum(p[k] for k in keep)
        return [(self.bank[k][1], p[k] / t) for k in keep]

    def _likelihoods(self, seat, dead):
        self.members = self._members_for(self._players[seat])
        return PopulationOracleAgent._likelihoods(self, seat, dead)

    def _posterior_equity(self, obs):
        self._players = obs.players
        return super()._posterior_equity(obs)

    def act(self, obs):
        if self._my_hole is None:
            self._my_hole = list(obs.hole)
        return super().act(obs)

    def end_hand(self, result):
        super().end_hand(result)
        t0 = time.time()
        shown = [c for s in result.shown if s for c in s]
        dead = set(result.board) | set(shown) | set(self._my_hole or [])
        pool = None
        for i in range(result.n_players):
            steps = self.rec.get(i)
            if i == self._seat or not steps:
                continue
            if result.shown[i]:
                cands = [tuple(result.shown[i])]
            else:
                if pool is None:
                    pool = [h for h in COMBOS if h[0] not in dead and h[1] not in dead]
                cands = self.orng.sample(pool, self.samples)
            lp = self.logpost.setdefault(result.players[i], [0.0] * len(self.bank))
            for k, (_, proto) in enumerate(self.bank):
                tot = 0.0
                for h in cands:
                    inst = copy.deepcopy(proto, _shared_memo(proto))
                    inst.new_hand(i, result.n_players)
                    _reseed(inst, self.orng)
                    lik, _ = self._run([inst], steps, h)
                    tot += lik
                lp[k] += math.log(tot / len(cands))
        self.ident_seconds += time.time() - t0

    def _log(self, obs, eq_fair, posts, a):
        """The fair oracle's diagnostic row plus the bank posterior of the players in this decision."""
        real = self.log_path
        fd, tmp = tempfile.mkstemp(suffix=".jsonl")
        os.close(fd)
        try:
            self.log_path = tmp
            super()._log(obs, eq_fair, posts, a)
            row = json.loads(open(tmp).read())
        finally:
            self.log_path = real
            os.unlink(tmp)
        row["ident"] = {obs.players[s]: sorted(((round(p, 4), self.bank[k][0]) for k, p in
                                               enumerate(self._post(obs.players[s])) if p >= 0.01), reverse=True)
                        for s in posts}
        row["ident_secs"] = round(self.ident_seconds, 2)
        with open(real, "a") as f:
            f.write(json.dumps(row) + "\n")
