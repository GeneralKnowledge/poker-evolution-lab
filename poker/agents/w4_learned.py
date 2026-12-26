"""W4 learned population likelihoods: P(action | public context, hand bucket), estimated from recorded play of a
population (opponents' actions with their hole cards, from simulated tournaments on training seeds), used in place
of program replay inside the fair/population oracle's exact multiway posterior.

Unlike w4pop2/w4bank this needs no opponent programs at decision time: only a count table. `population` selects a
per-field table; "pooled" uses one table fitted on all fields together (the field is not known).

Hand bucket: pre-flop, starting-hand percentile in 8 bands; post-flop, the hand's current strength percentile among
all combos not blocked by the board (8 bands) plus a flush-draw flag on flop and turn. Context: street, facing a bet,
price band, heads-up or multiway, effective stack band. Action: fold, check, call, small bet/raise (adds <= 0.6 pot),
big bet/raise, all in. Probabilities are smoothed towards the context's action frequencies (backoff), then mixed
with a small tremble.
"""
from __future__ import annotations

import json
import math
import os

from ..strategy.cards import DECK
from ..strategy.equity import preflop_rank
from ..strategy.fasteval import ID, ev
from .w4_bank import FairOracleV2
from .w4_fair import COMBOS

ACTS = ("f", "k", "c", "rs", "rb", "ai")
TABLE = os.path.join(os.path.dirname(__file__), "data", "w4_learned_v0.json")
_RANKS = {}


def board_ranks(board):
    """{combo: strength percentile in [0, 1], 1 = best} over combos not blocked by the board."""
    key = tuple(board)
    t = _RANKS.get(key)
    if t is None:
        b = [ID[c] for c in board]
        sb = set(board)
        vals = [(ev([ID[h[0]], ID[h[1]]] + b), h) for h in COMBOS if h[0] not in sb and h[1] not in sb]
        vals.sort(key=lambda x: -x[0])  # weakest first (phevaluator: lower rank = stronger)
        n = len(vals)
        t = {}
        i = 0
        while i < n:  # ties share their mid percentile
            j = i
            while j + 1 < n and vals[j + 1][0] == vals[i][0]:
                j += 1
            p = ((i + j) / 2 + 0.5) / n
            for k in range(i, j + 1):
                t[vals[k][1]] = p
            i = j + 1
        if len(_RANKS) > 4096:
            _RANKS.clear()
        _RANKS[key] = t
    return t


def hand_bucket(hole, board):
    if not board:
        return "p%d" % min(7, int(preflop_rank(list(hole)) * 8))
    h = tuple(hole) if tuple(hole) in board_ranks(board) else (hole[1], hole[0])
    b = min(7, int(board_ranks(board)[h] * 8))
    fd = ""
    if len(board) < 5:
        suits = [c[1] for c in board]
        if any(suits.count(c[1]) + sum(x[1] == c[1] for x in hole) == 4 for c in hole):
            fd = "d"
    return "s%d%s" % (b, fd)


def context(obs):
    price = obs.to_call / (obs.pot + obs.to_call) if obs.to_call else 0.0
    pb = "0" if not obs.to_call else ("a" if price < 0.25 else ("b" if price < 0.4 else "c"))
    opp = [i for i in range(obs.n_players) if i != obs.seat and obs.active[i]]
    eff = min(obs.my_stack + obs.my_bet, max([obs.stacks[i] + obs.bets[i] for i in opp] or [0])) / obs.bb
    eb = "s" if eff < 15 else ("m" if eff < 40 else "d")
    return "%d%s%s%s" % (obs.street, pb, "h" if len(opp) == 1 else "m", eb)


def action_class(obs, legal):
    kind, amt = legal
    if kind == "f":
        return "f"
    if kind == "c":
        return "c" if obs.to_call else "k"
    if amt >= obs.my_stack + obs.my_bet:
        return "ai"
    added = amt - obs.my_bet
    return "rs" if added <= 0.6 * (obs.pot + obs.to_call) else "rb"


class Table:
    """Smoothed P(action | context, bucket) from counts {pop: {ctx: {bucket: {act: n}}}}."""

    def __init__(self, counts, alpha=4.0, eps=0.02):
        self.c, self.alpha, self.eps = counts, alpha, eps
        self._memo = {}

    def prob(self, pop, ctx, bucket, act):
        k = (pop, ctx, bucket, act)
        v = self._memo.get(k)
        if v is None:
            v = self._memo[k] = self._prob(pop, ctx, bucket, act)
        return v

    def _prob(self, pop, ctx, bucket, act):
        cc = self.c.get(pop, {}).get(ctx)
        if not cc:
            return 1.0 / len(ACTS)
        tot = {}
        for b in cc.values():
            for a, n in b.items():
                tot[a] = tot.get(a, 0) + n
        T = sum(tot.values())
        base = (tot.get(act, 0) + 0.5) / (T + 0.5 * len(ACTS))
        bb = cc.get(bucket, {})
        nb = sum(bb.values())
        p = (bb.get(act, 0) + self.alpha * base) / (nb + self.alpha)
        return (1 - self.eps) * p + self.eps / len(ACTS)


class LearnedPopOracle(FairOracleV2):
    """Fair-oracle machinery (exact joint multiway posterior, same node, same L1.1 rules) with the per-combo
    likelihood taken from the learned table instead of replaying programs."""
    name = "w4learn"

    def __init__(self, seed: int = 0, population: str = "pooled", node: str = "post_facing", table: str = TABLE, **kw):
        super().__init__(seed, node=node, **kw)
        self.pop = population
        self.table = Table(json.load(open(table))["counts"])

    def _snapshot(self, seat, agent):
        self.snap[seat] = None  # no program copies: nothing about the opponent beyond its public actions

    def _likelihoods(self, seat, dead):
        steps = self.rec.get(seat, [])
        key = (seat, len(steps), tuple(sorted(dead)))
        if key in self._cache:
            return self._cache[key]
        feats = [(context(pub), action_class(pub, want), list(pub.board)) for pub, want in steps]
        out = {}
        for h in COMBOS:
            if h[0] in dead or h[1] in dead:
                continue
            lp = 0.0
            for ctx, act, board in feats:
                if h[0] in board or h[1] in board:
                    lp = -1e9
                    break
                lp += math.log(self.table.prob(self.pop, ctx, hand_bucket(h, board), act))
            out[h] = math.exp(lp) if lp > -1e8 else 0.0
        self._cache[key] = out
        return out


TABLE_BROAD = os.path.join(os.path.dirname(__file__), "data", "w4_learned_b0.json")
_SESSION = {}  # (session key) -> observed expected counts; persists across tournaments in one process


class AdaptiveTable(Table):
    """Prior counts (the broad table's pooled counts, rescaled to `k` pseudo-decisions per context) plus counts
    observed at this table's population. Observed counts are expected counts: exact where cards were shown,
    otherwise spread over hand buckets by the posterior given that hand's actions (one EM step per hand)."""

    def __init__(self, prior, obs, k=200.0, **kw):
        super().__init__({}, **kw)
        self.prior, self.obs, self.k, self._cc = prior, obs, k, {}

    def counts(self, ctx):
        pc = self.prior.get(ctx, {})
        tot = sum(n for b in pc.values() for n in b.values())
        s = self.k / tot if tot else 0.0
        out = {}
        for b, acts in pc.items():
            for a, n in acts.items():
                out.setdefault(b, {})[a] = n * s
        for b, acts in self.obs.get(ctx, {}).items():
            for a, n in acts.items():
                out.setdefault(b, {})[a] = out.get(b, {}).get(a, 0.0) + n
        return out

    def _prob(self, pop, ctx, bucket, act):
        if not self._memo:
            self._cc = {}
        cc = self._cc.get(ctx)
        if cc is None:
            cc = self._cc[ctx] = self.counts(ctx)
        self.c = {pop: {ctx: cc}}
        return super()._prob(pop, ctx, bucket, act)


class AdaptiveLearnedOracle(LearnedPopOracle):
    """Broad-prior learned likelihoods that adapt to the opponents actually met, from public information only:
    every opponent's actions, plus hole cards only when shown at showdown. Learning persists across tournaments of
    one session (`session` key), as a player's knowledge of a stakes' player pool would. adapt=False keeps the
    broad prior fixed (the non-adaptive control)."""
    name = "w4adapt"

    def __init__(self, seed: int = 0, session: str = "default", k: float = 200.0, adapt: bool = True,
                 node: str = "post_facing", table: str = TABLE_BROAD, **kw):
        super().__init__(seed, population="pooled", node=node, table=table, **kw)
        prior = self.table.c["pooled"]
        self.obs = _SESSION.setdefault((session, k, adapt), {})
        self.table = AdaptiveTable(prior, self.obs, k=k)
        self.adapt, self.hands_seen = adapt, 0

    def observe(self, result, rec, my_hole):
        """Update from one finished hand (public actions + shown cards)."""
        if not self.adapt:
            return
        board = list(result.board)
        shown_cards = {c for s in result.shown if s for c in s}
        for i, steps in rec.items():
            if not steps:
                continue
            feats = [(context(pub), action_class(pub, want), list(pub.board)) for pub, want in steps]
            if result.shown[i]:
                h = tuple(result.shown[i])
                post = {h: 1.0}
            else:
                dead = set(board) | set(my_hole or []) | shown_cards
                lk = {}
                for h in COMBOS:
                    if h[0] in dead or h[1] in dead:
                        continue
                    lp = 0.0
                    for ctx, act, b in feats:
                        lp += math.log(self.table.prob("pooled", ctx, hand_bucket(h, b), act))
                    lk[h] = lp
                m = max(lk.values())
                w = {h: math.exp(v - m) for h, v in lk.items()}
                t = sum(w.values())
                post = {h: v / t for h, v in w.items()}
            for ctx, act, b in feats:
                acc = {}
                for h, p in post.items():
                    bk = hand_bucket(h, b)
                    acc[bk] = acc.get(bk, 0.0) + p
                cell = self.obs.setdefault(ctx, {})
                for bk, p in acc.items():
                    cell.setdefault(bk, {})
                    cell[bk][act] = cell[bk].get(act, 0.0) + p
        self.table._memo.clear()
        self.table._cc = {}
        self.hands_seen += 1


class GuardedBroadOracle(AdaptiveLearnedOracle):
    """The fixed broad table with a readability guard. After each hand it scores every opponent action by the
    table's predictive probability (hand marginalised over the posterior from that player's earlier actions in the
    hand) against the context-only probability. The log-ratio is summed over the session's population. While
    that sum is below `margin` after at least `min_actions` actions, `fallback` is True and L1.1 keeps its own
    ranges. Public information only; shown cards are not needed."""
    name = "w4guard"

    def __init__(self, seed: int = 0, session: str = "default", margin: float = 0.0, min_actions: int = 30, **kw):
        super().__init__(seed, session=session, adapt=False, **kw)
        self.score = _SESSION.setdefault((session, "guard", margin, min_actions), {"lr": 0.0, "n": 0})
        self.margin, self.min_actions = margin, min_actions

    @property
    def fallback(self):
        s = self.score
        return s["n"] >= self.min_actions and s["lr"] < self.margin

    def _ctx_only(self, ctx, act):
        cc = self.table.counts(ctx)
        tot = {}
        for b in cc.values():
            for a, n in b.items():
                tot[a] = tot.get(a, 0) + n
        T = sum(tot.values())
        return (tot.get(act, 0) + 0.5) / (T + 0.5 * len(ACTS)) if T else 1.0 / len(ACTS)

    def observe(self, result, rec, my_hole):
        dead = set(result.board) | set(my_hole or [])
        for i, steps in rec.items():
            if not steps:
                continue
            combos = [h for h in COMBOS if h[0] not in dead and h[1] not in dead]
            logw = {h: 0.0 for h in combos}
            for pub, want in steps:
                ctx, act, b = context(pub), action_class(pub, want), list(pub.board)
                live = [h for h in combos if h[0] not in b and h[1] not in b]
                m = max(logw[h] for h in live)
                w = {h: math.exp(logw[h] - m) for h in live}
                t = sum(w.values())
                pa = {h: self.table.prob("pooled", ctx, hand_bucket(h, b), act) for h in live}
                pred = sum(w[h] * pa[h] for h in live) / t
                self.score["lr"] += math.log(pred) - math.log(self._ctx_only(ctx, act))
                self.score["n"] += 1
                for h in live:
                    logw[h] += math.log(pa[h])
                combos = live


class GuardedBroadAgent(GuardedBroadOracle):
    """Playing arm "w4guard[:<session>]": L1.1's rules, with the guarded broad table's equity when facing a
    post-flop bet; L1.1's own ranges while the readability guard is in fallback. Learns only the guard score,
    from public actions, across the tournaments one process plays for `session` (a field = a player pool)."""
    name = "w4guard"

    def _install(self, seat, agent):
        from .w4_fair import FairOracleAgent
        FairOracleAgent._install(self, seat, agent)  # public-action recorder only: no program copies

    def use_oracle(self, obs):
        return super().use_oracle(obs) and not self.fallback

    def act(self, obs):
        self._my_hole = list(obs.hole)
        return super().act(obs)

    def new_hand(self, seat, n):
        self._my_hole = None
        super().new_hand(seat, n)

    def end_hand(self, result):
        super().end_hand(result)
        self.observe(result, self.rec, self._my_hole)
