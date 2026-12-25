"""W4 fair information oracle (weakness programme, diagnostic only; never a candidate).

L1.1 (`e1b_hu_sc`) with its decision rules unchanged. At the chosen node (default: post-flop, facing a bet) its
equity estimate is replaced by equity against the POSTERIOR over the live opponents' hands, computed from:

  prior       every two-card combo not blocked by L1.1's own cards or the board (uniform, as dealt)
  likelihood  P(the actions this opponent actually took this hand | candidate hand, its exact program),
              estimated by replaying a copy of the opponent's real agent object against each candidate hand
  joint       independent per-opponent posteriors combined by rejection sampling: joint draws with
              overlapping cards are rejected, which is exactly prior(no overlap) x product of likelihoods

What the oracle may use (user's conditions, 25 December 16:06Z):
  - the opponent's exact program and configuration: a deep copy of the real agent object, taken at the start of
    the hand, before it has seen any card of this hand. Its state then holds only what it learned from earlier
    hands' public results (opponent statistics) and its own past decisions.
  - the public observation each opponent saw at each of its decisions this hand (obs with the hole cards
    removed) and the action it took. Never a later action.
What it never uses: any opponent's hole cards, the deck, any agent's random seed or RNG state (every
random.Random inside a copy is reseeded from the oracle's own RNG before a replay), future actions.

Likelihood estimate: each candidate hand is replayed K times through the opponent's decisions of this hand in
order (a fresh copy per run, the recorded public observation with the candidate hand, the action compared after
the engine's own legalisation). Per step p_k = (runs still matching that also match now / runs still matching)
x (1 - eps) + eps / 3 (a tremble, so no hand is ever impossible because of Monte Carlo noise in the opponent's
own equity estimates). Raises must match the legalised raise-to amount.

The true cards are read only for logging (never before the decision is made, with a separate RNG), so per-decision
diagnostics (posterior probability of the true hand, equity under L1.1 / fair / true) can be written when
W4_LOG is set.

    make("w4fair:post_facing", seed)
"""
from __future__ import annotations

import copy
import json
import os
import random
import sys
import time

from . import mathematical
from .l1_shovecall import ShoveCallAgent
from ..environment.actions import FOLD, RAISE
from ..strategy.cards import DECK
from ..strategy.equity import showdown_equity
from ..strategy.fasteval import ID, ev

NODES = ("post_facing", "post_all")
COMBOS = [(DECK[i], DECK[j]) for i in range(52) for j in range(i + 1, 52)]


def _frame_local(name):
    f = sys._getframe(2)
    while f is not None:
        if f.f_code.co_name == "play_hand" and name in f.f_locals:
            return f.f_locals[name]
        f = f.f_back
    raise RuntimeError("w4fair: not called from play_hand")


def _legal(obs, act):
    """The action as the engine applies it: (kind, amount or 0)."""
    if act.kind == FOLD and obs.can_fold:
        return ("f", 0)
    if act.kind == RAISE and obs.can_raise:
        return ("r", max(obs.min_raise_to, min(obs.max_raise_to, int(act.amount))))
    return ("c", 0)


def _shared_memo(obj, depth=0, memo=None):
    """Large read-only arrays (network weights) are shared, not copied."""
    import numpy as np
    memo = {} if memo is None else memo
    if depth > 3:
        return memo
    if isinstance(obj, np.ndarray):
        if obj.size > 1000:
            memo[id(obj)] = obj
        return memo
    if isinstance(obj, dict):
        for v in obj.values():
            _shared_memo(v, depth + 1, memo)
    elif hasattr(obj, "__dict__") and not isinstance(obj, type):
        for v in vars(obj).values():
            _shared_memo(v, depth + 1, memo)
    return memo


def _reseed(obj, rng, depth=0, seen=None):
    """Replace every random.Random reachable from obj by one seeded from the oracle's RNG."""
    seen = set() if seen is None else seen
    if depth > 4 or id(obj) in seen:
        return
    seen.add(id(obj))
    if isinstance(obj, dict):
        items = list(obj.items())
    elif hasattr(obj, "__dict__") and not isinstance(obj, type):
        items = list(vars(obj).items())
    elif isinstance(obj, list):
        items = list(enumerate(obj))
    else:
        return
    for k, v in items:
        if isinstance(v, random.Random):
            new = random.Random(rng.getrandbits(64))
            if isinstance(obj, (dict, list)):
                obj[k] = new
            else:
                setattr(obj, k, new)
        elif isinstance(v, (dict, list)) or (hasattr(v, "__dict__") and not isinstance(v, type)):
            _reseed(v, rng, depth + 1, seen)


class FairOracleAgent(ShoveCallAgent):
    name = "w4fair"

    def __init__(self, seed: int = 0, node: str = "post_facing", reps: int = 4, post_reps: int = 2, eps: float = 0.05,
                 joint: int = 400):
        super().__init__(seed)
        assert node in NODES, node
        self.node, self.reps, self.post_reps, self.eps, self.joint = node, reps, post_reps, eps, joint
        self.orng = random.Random(seed * 7919 + 13)  # the oracle's own randomness
        self._cache = {}
        self.snap = {}      # seat -> deep copy of that opponent at hand start (before it saw a card)
        self.rec = {}       # seat -> [(public obs, legal action)]
        self.used = 0
        self.seconds = 0.0
        self.log_path = os.environ.get("W4_LOG")

    # ---- recording (public information only) ----
    def _snapshot(self, seat, agent):
        memo = _shared_memo(agent)
        box = getattr(agent, "_w4_installed", None)
        if box is not None:
            memo[id(box)] = box  # never copy the oracle through the recording wrapper
        c = copy.deepcopy(agent, memo)
        for k in ("act", "new_hand", "_w4_installed"):
            c.__dict__.pop(k, None)  # drop the recording wrappers: the copy runs the plain program
        self.snap[seat] = c

    def _install(self, seat, agent):
        oracle = self
        if getattr(agent, "_w4_installed", None) is not None:
            agent._w4_installed[0] = (oracle, seat)
            return
        box = [(oracle, seat)]
        orig_new, orig_act = agent.new_hand, agent.act

        def new_hand(s, n):
            orig_new(s, n)
            o, st = box[0]
            if o is not None and st == s:
                o._snapshot(s, agent)

        def act(obs):
            a = orig_act(obs)
            o, st = box[0]
            if o is not None and st == obs.seat:
                pub = copy.copy(obs)
                pub.hole = None
                pub.history = list(obs.history)
                o.rec.setdefault(st, []).append((pub, _legal(obs, a)))
            return a

        agent.new_hand, agent.act = new_hand, act
        agent._w4_installed = box

    def new_hand(self, seat, n):
        super().new_hand(seat, n)
        self.snap, self.rec, self._cache = {}, {}, {}
        agents = _frame_local("agents")
        for j, ag in enumerate(agents):
            if j == seat:
                continue
            self._install(j, ag)
            if j < seat:  # its new_hand already ran this hand (agents are started in seat order)
                self._snapshot(j, ag)

    # ---- inference ----
    def _fresh(self, snap, n):
        out = []
        for _ in range(n):
            c = copy.deepcopy(snap, _shared_memo(snap))
            _reseed(c, self.orng)
            out.append(c)
        return out

    def _run(self, copies, steps, hole):
        """Replay `steps` with `hole` on the live copies; returns (likelihood factor, copies still matching)."""
        lik, alive, u = 1.0, copies, self.eps / 3
        for pub, want in steps:
            if not alive:
                lik *= u
                continue
            ok = []
            for c in alive:
                o = copy.copy(pub)
                o.hole = list(hole)
                o.history = list(pub.history)
                if _legal(o, c.act(o)) == want:
                    ok.append(c)
            lik *= (len(ok) / len(alive)) * (1 - self.eps) + u
            alive = ok
        return lik, alive

    def _likelihoods(self, seat, dead):
        """{combo: likelihood} for one opponent over combos not blocked by `dead` (public cards + my hole).

        Pre-flop steps are replayed once per starting-hand class (rank pair + suited), with `reps` runs, on one
        unblocked member of the class: pre-flop play cannot depend on suits beyond suitedness, and card removal
        is a negligible effect there. Post-flop steps are replayed per combo, continuing a copy of each class
        run that still matched (so the post-flop replay has the state a real pre-flop history would leave)."""
        steps = self.rec.get(seat, [])
        key = (seat, len(steps), tuple(sorted(dead)))
        if key in self._cache:
            return self._cache[key]
        snap = self.snap[seat]
        pre = [x for x in steps if x[0].street == 0]
        post = [x for x in steps if x[0].street > 0]
        u = self.eps / 3
        by_class = {}
        for h in COMBOS:
            if h[0] in dead or h[1] in dead:
                continue
            r = sorted((h[0][0], h[1][0]), key="23456789TJQKA".index)
            by_class.setdefault((r[0], r[1], h[0][1] == h[1][1]), []).append(h)
        out = {}
        for cls, members in by_class.items():
            plik, alive = self._run(self._fresh(snap, self.reps), pre, members[0]) if pre else \
                (1.0, self._fresh(snap, self.reps) if post else [])
            for h in members:
                if not post:
                    out[h] = plik
                elif not alive:
                    out[h] = plik * u ** len(post)
                else:
                    # The class runs are reused for every member (no copy): post-flop decisions of these
                    # programs read their state but do not change it within a hand (checked by the
                    # reproduction rate of the true hand, logged per decision). Fresh randomness per member.
                    runs = alive[:self.post_reps]
                    for c in runs:
                        _reseed(c, self.orng)
                    l2, _ = self._run(runs, post, h)
                    out[h] = plik * l2
        self._cache[key] = out
        return out

    def _step_matches(self, seat, h, reps, rng):
        """Diagnostics: per step, the share of `reps` replays of hand h that reproduce the recorded action."""
        out = []
        steps = self.rec.get(seat, [])
        snap = self.snap[seat]
        copies = []
        for _ in range(reps):
            c = copy.deepcopy(snap, _shared_memo(snap))
            _reseed(c, rng)
            copies.append(c)
        for pub, want in steps:
            m = 0
            for c in copies:
                o = copy.copy(pub)
                o.hole = list(h)
                o.history = list(pub.history)
                m += _legal(o, c.act(o)) == want
            out.append(round(m / reps, 2))
        return out

    def _posterior_equity(self, obs):
        dead = set(obs.hole) | set(obs.board)
        opps = [s for s in range(obs.n_players) if s != obs.seat and obs.active[s]]
        posts = {}
        for s in opps:
            lk = self._likelihoods(s, dead)
            tot = sum(lk.values())
            combos = list(lk)
            weights = [lk[h] / tot for h in combos]
            posts[s] = (combos, weights)
        me = [ID[c] for c in obs.hole]
        board = list(obs.board)
        need = 5 - len(board)
        total, n = 0.0, 0
        tries = 0
        while n < self.joint and tries < self.joint * 20:
            tries += 1
            hands = [self.orng.choices(posts[s][0], posts[s][1])[0] for s in opps]
            cards = [c for h in hands for c in h]
            if len(set(cards)) != len(cards):
                continue  # overlapping joint deal: rejected (exact joint posterior)
            used = dead | set(cards)
            rest = [c for c in DECK if c not in used]
            run = board + (self.orng.sample(rest, need) if need else [])
            bi = [ID[c] for c in run]
            mine = ev(me + bi)
            best = min(ev([ID[h[0]], ID[h[1]]] + bi) for h in hands)
            total += 1.0 if mine < best else (0.5 if mine == best else 0.0)  # ties approximated as halves
            n += 1
        return total / max(1, n), posts

    def use_oracle(self, obs) -> bool:
        if obs.street == 0:
            return False
        return self.node == "post_all" or obs.to_call > 0

    def act(self, obs):
        if not self.use_oracle(obs):
            return super().act(obs)
        t0 = time.time()
        eq_fair, posts = self._posterior_equity(obs)
        self.seconds += time.time() - t0

        def fair_equity(hole, board, widths, samples, _rng, keeps=None):
            return eq_fair

        orig = mathematical.equity_vs_ranges
        mathematical.equity_vs_ranges = fair_equity
        try:
            self.used += 1
            a = super().act(obs)
        finally:
            mathematical.equity_vs_ranges = orig
        if self.log_path:
            self._log(obs, eq_fair, posts, a)
        return a

    def _log(self, obs, eq_fair, posts, a):
        """Diagnostics after the decision; never feeds back into play (separate RNG, no state kept)."""
        holes = _frame_local("holes")
        lrng = random.Random(self.orng.random())
        widths, keeps = self._ranges(obs)
        eq_l11 = mathematical.equity_vs_ranges(obs.hole, obs.board, widths, 300, lrng, keeps)
        live = [holes[s] if (s == obs.seat or obs.active[s]) else None for s in range(obs.n_players)]
        eq_true = showdown_equity(live, list(obs.board), 300, lrng)[obs.seat]
        ptrue = {}
        for s, (combos, w) in posts.items():
            h = tuple(sorted(holes[s], key=DECK.index))
            ptrue[s] = w[combos.index(h)] if h in combos else None
        repro = {str(s): self._step_matches(s, holes[s], 8, lrng) for s in posts}
        steps = {str(s): [w for _, w in self.rec.get(s, [])] for s in posts}
        row = {"repro_true": repro, "steps": steps, "street": obs.street, "n_opp": len(posts), "to_call": obs.to_call, "pot": obs.pot,
               "eq_l11": round(eq_l11, 4), "eq_fair": round(eq_fair, 4), "eq_true": round(eq_true, 4),
               "p_true": {str(k): v for k, v in ptrue.items()}, "n_cand": {str(k): len(v[0]) for k, v in posts.items()},
               "opp": [obs.players[s] for s in posts], "action": a.kind,
               "secs": round(self.seconds, 3), "hand_no": (obs.tournament or {}).get("hand_no")}
        with open(self.log_path, "a") as f:
            f.write(json.dumps(row) + "\n")


class PopulationOracleAgent(FairOracleAgent):
    """W4 ladder, rung 1: the population-known oracle.

    Knows the opponent's POPULATION (the program list of the field it was drawn from, research/w1_play.W1_FIELDS,
    with each program weighted by how often it appears there), not which program this player runs and not
    this player's own history. Per opponent:

        likelihood(h) = sum_k w_k * L_k(h),   L_k = the fair oracle's replay likelihood under a FRESH instance of
                                               program k (its code and configuration, no learned statistics)

    The mixture is per hand (the whole action sequence of this hand under one program). Nothing carries over
    between hands: no identification from earlier hands (that is rung 2, the bank-selected oracle). Everything
    else (replays, tremble, pre-flop classes, joint with blockers, logging) is the fair oracle's, unchanged.
    For single-program fields this differs from the fair oracle only by the individual's learned state.
    """
    name = "w4pop"

    def __init__(self, seed: int = 0, population: str = "competent", node: str = "post_facing", **kw):
        super().__init__(seed, node=node, **kw)
        from research.w1_play import W1_FIELDS
        from tournaments.opponents import make
        specs = W1_FIELDS[population]
        self.population = population
        counts = {}
        for sp in specs:
            counts[sp] = counts.get(sp, 0) + 1
        prng = random.Random(seed * 104729 + 7)
        self.members = [(make(sp, prng.randrange(2**31)), c / len(specs)) for sp, c in counts.items()]

    def _snapshot(self, seat, agent):
        """No copy of the real player: the population members stand in for it."""
        self.snap[seat] = None

    def _likelihoods(self, seat, dead):
        steps = self.rec.get(seat, [])
        key = (seat, len(steps), tuple(sorted(dead)))
        if key in self._cache:
            return self._cache[key]
        mix = {}
        for proto, w in self.members:
            inst = copy.deepcopy(proto, _shared_memo(proto))
            inst.new_hand(seat, self._n_players)
            self.snap[seat] = inst
            self._cache.pop(key, None)
            lk = FairOracleAgent._likelihoods(self, seat, dead)
            self._cache.pop(key, None)
            for h, v in lk.items():
                mix[h] = mix.get(h, 0.0) + w * v
        self.snap[seat] = None
        self._cache[key] = mix
        return mix

    def new_hand(self, seat, n):
        self._n_players = n
        super().new_hand(seat, n)

    def _step_matches(self, seat, h, reps, rng):
        return []  # the reproduction diagnostic needs the real program; not available to this oracle
