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
                 floor: float = 0.02, draws: int = 6, **kw):
        FairOracleAgent.__init__(self, seed, node=node, **kw)
        from research.w1_play import W1_FIELDS
        from tournaments.opponents import make
        specs = sorted({sp for f in W1_FIELDS.values() for sp in f})
        prng = random.Random(seed * 104729 + 11)
        self.bank = [(sp, make(sp, prng.randrange(2**31))) for sp in specs]
        self.samples, self.top, self.floor, self.draws = samples, top, floor, draws
        self._rand_cache = {}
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

    def _randomised(self, proto):
        """True if the program draws random choices when a hand starts (weak:beginner draws its mode and bet size,
        baitswitch the length of its next phase). Those draws are not observable, so they are averaged over."""
        k = id(proto)
        if k not in self._rand_cache:
            c = copy.deepcopy(proto, _shared_memo(proto))
            rng = getattr(c, "rng", None)
            before = rng.getstate() if rng is not None else None
            c.new_hand(0, 6)
            self._rand_cache[k] = rng is not None and rng.getstate() != before
        return self._rand_cache[k]

    def _instance(self, proto, seat, n):
        inst = copy.deepcopy(proto, _shared_memo(proto))
        _reseed(inst, self.orng)  # fresh randomness BEFORE the hand starts, so start-of-hand draws vary
        inst.new_hand(seat, n)
        return inst

    def _likelihoods(self, seat, dead):
        """Posterior mixture over the bank; a program with start-of-hand random draws enters as `draws`
        independent draws (equal shares of its weight), i.e. its likelihood is averaged over those draws."""
        steps = self.rec.get(seat, [])
        key = (seat, len(steps), tuple(sorted(dead)))
        if key in self._cache:
            return self._cache[key]
        mix = {}
        for proto, w in self._members_for(self._players[seat]):
            nd = self.draws if self._randomised(proto) else 1
            for _ in range(nd):
                self.snap[seat] = self._instance(proto, seat, self._n_players)
                self._cache.pop(key, None)
                lk = FairOracleAgent._likelihoods(self, seat, dead)
                self._cache.pop(key, None)
                for h, v in lk.items():
                    mix[h] = mix.get(h, 0.0) + w / nd * v
        self.snap[seat] = None
        self._cache[key] = mix
        return mix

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
                    inst = self._instance(proto, i, result.n_players)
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


class PopulationOracleV2(BankOracleAgent):
    """Population-known oracle with start-of-hand random draws averaged over (the frozen w4pop instantiates each
    program once per hand from the same RNG state, so weak:beginner was modelled as one fixed mode and size).
    Same field mixture as w4pop; no identification across hands."""
    name = "w4pop2"

    def __init__(self, seed: int = 0, population: str = "competent", node: str = "post_facing", **kw):
        super().__init__(seed, node=node, **kw)
        from research.w4_fields import ALL_FIELDS
        from tournaments.opponents import make
        specs = ALL_FIELDS[population]
        counts = {}
        for sp in specs:
            counts[sp] = counts.get(sp, 0) + 1
        prng = random.Random(seed * 104729 + 7)
        self.pop_members = [(make(sp, prng.randrange(2**31)), c / len(specs)) for sp, c in counts.items()]

    def _members_for(self, name):
        return self.pop_members

    def end_hand(self, result):
        FairOracleAgent.end_hand(self, result)

    def _log(self, obs, eq_fair, posts, a):
        FairOracleAgent._log(self, obs, eq_fair, posts, a)


class FairOracleV2(FairOracleAgent):
    """Fair oracle whose copies start from the opponent's state BEFORE this hand began (taken when its previous
    hand ended), with the hand's start re-run under fresh randomness. The frozen w4fair copied the opponent after
    its new_hand, so it knew that hand's start-of-hand random draws (weak:beginner's mode and bet size,
    baitswitch's phase length): private random state the fair oracle must not have. Fallback for an opponent
    whose pre-hand state is unavailable (first hand, seated before the oracle): the frozen snapshot."""
    name = "w4fair2"

    def new_hand(self, seat, n):
        self._n_players, self._pre, self._seat_me = n, {}, seat
        super().new_hand(seat, n)

    def _clean_copy(self, agent):
        memo = _shared_memo(agent)
        box = getattr(agent, "_w4_installed", None)
        if box is not None:
            memo[id(box)] = box
        prev = agent.__dict__.get("_w4_pre")
        if prev is not None:
            memo[id(prev)] = None
        c = copy.deepcopy(agent, memo)
        for k in ("act", "new_hand", "end_hand", "_w4_installed", "_w4_pre"):
            c.__dict__.pop(k, None)
        return c

    def _install(self, seat, agent):
        fresh = getattr(agent, "_w4_installed", None) is None
        if fresh and seat > self._seat_me:  # its new_hand has not run yet this hand
            agent._w4_pre = self._clean_copy(agent)
        super()._install(seat, agent)
        if "end_hand" not in agent.__dict__:
            orig_end = agent.end_hand
            oracle = self

            def end_hand(res):
                orig_end(res)
                agent._w4_pre = oracle._clean_copy(agent)
            agent.end_hand = end_hand

    def _snapshot(self, seat, agent):
        pre = agent.__dict__.get("_w4_pre")
        if pre is None:
            super()._snapshot(seat, agent)
            # Fallback (first hand, opponent seated before the oracle): the copy is from after its start-of-hand
            # draws. For a program that makes such draws, re-run the hand start on each copy under fresh
            # randomness so the copy does not carry this hand's draw.
            if self._draws_at_start(agent):
                self._pre[id(self.snap[seat])] = (seat, self._n_players)
            return
        self.snap[seat] = pre
        self._pre[id(pre)] = (seat, self._n_players)

    def _draws_at_start(self, agent):
        c = self._clean_copy(agent)
        rng = getattr(c, "rng", None)
        if rng is None:
            return False
        before = rng.getstate()
        c.new_hand(0, 6)
        return rng.getstate() != before

    def _fresh(self, snap, n):
        out = super()._fresh(snap, n)  # deep copies with fresh randomness
        meta = self._pre.get(id(snap))
        if meta is not None:
            for c in out:
                c.new_hand(*meta)
        return out

    def _step_matches(self, seat, h, reps, rng):
        snap = self.snap[seat]
        meta = self._pre.get(id(snap))
        if meta is None:
            return super()._step_matches(seat, h, reps, rng)
        c = copy.deepcopy(snap, _shared_memo(snap))
        _reseed(c, rng)
        c.new_hand(*meta)
        self.snap[seat] = c
        try:
            return super()._step_matches(seat, h, reps, rng)
        finally:
            self.snap[seat] = snap


class HierarchicalOracle(BankOracleAgent):
    """Population first, then the player: the bank's identity posterior starts from the field's program frequencies
    (mass 1 - `eps` on the field's programs, `eps` spread over the other bank programs as an open-set guard) instead
    of a flat prior over all 21, so hand 1 behaves like the population oracle and evidence shrinks each player's
    weights towards their own program. `temper` (0-1] scales each hand's log-likelihood, damping the noise of the
    sampled-hand identity update. Knows the field's program list, like w4pop2; no hidden information."""
    name = "w4hier"

    def __init__(self, seed: int = 0, population: str = "competent", node: str = "post_facing", eps: float = 0.05,
                 temper: float = 1.0, top: int = 6, floor: float = 0.01, **kw):
        super().__init__(seed, node=node, top=top, floor=floor, **kw)
        from research.w4_fields import ALL_FIELDS
        specs = ALL_FIELDS[population]
        inside = {sp: specs.count(sp) / len(specs) for sp in set(specs)}
        out = [sp for sp, _ in self.bank if sp not in inside]
        self.logprior = [math.log((1 - eps) * inside[sp]) if sp in inside else math.log(eps / max(1, len(out)))
                         for sp, _ in self.bank]
        self.temper = temper

    def _post(self, name):
        ll = self.logpost.get(name) or [0.0] * len(self.bank)
        lp = [a + self.temper * b for a, b in zip(self.logprior, ll)]
        m = max(lp)
        w = [math.exp(x - m) for x in lp]
        t = sum(w)
        return [x / t for x in w]
