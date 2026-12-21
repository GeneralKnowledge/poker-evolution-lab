"""EV decision candidate (grand plan M4 "Uses its reads"), basic version.

Pre-flop play and every multiway or thin-evidence spot are the Level 1 reference's (fallback, counted, and
written into the decision's reason as `guard`, so weak evidence never influences a decision silently). In a
heads-up post-flop spot against an opponent seen for at least `min_hands` hands, the agent:
  1. builds the opponent's weighted 1,326-combo range from this hand's public actions (poker.reads.ranges),
  2. samples `samples` opponent hands from it plus one random runout each, scoring win / tie / loss,
  3. predicts the opponent's response to a bet or raise per sampled hand with the same per-hand policy,
  4. compares the expected value of each option and takes the best:
       fold      0
       check     equity x pot                       (future betting ignored in v0)
       call      equity x (pot + to_call) - to_call
       bet/raise P(fold) x pot + sum over called hands of (win x (pot + 2 x size) - size); a re-raise is
                 treated as a fold by us (conservative)
One bet size (0.75 x pot, all-in below SPR 1.2) is used whatever the hand, so the size carries no information
(lesson of the C1 sizing screen). The reasons are recorded in `last` (and in receipts when wrapped).
"""
from __future__ import annotations

from ..environment.actions import CALL, FOLD, RAISE, Action
from ..strategy import bet_sizing as bs
from ..strategy.cards import DECK
from ..strategy.fasteval import ID, ev
from ..strategy.pot_odds import spr
from ..reads.player import PlayerModel
from ..reads.ranges import combos, player_stats, policy, ranges_for
from .e1b_hu import E1BHUAgent

SIZE = 0.75


class EVAgent(E1BHUAgent):
    name = "ev"

    def __init__(self, seed: int = 0, min_hands: int = 20, samples: int = 200, **kw):
        super().__init__(seed, **kw)
        self.reads = PlayerModel()
        self.min_hands, self.ev_samples = min_hands, samples
        self.counts = {"ev": 0, "fallback_multiway": 0, "fallback_thin": 0}

    def end_hand(self, result) -> None:
        super().end_hand(result)
        self.reads.update(result)

    def _postflop(self, obs):
        opp = [s for s in range(obs.n_players) if s != obs.seat and obs.active[s]]
        if len(opp) != 1:
            self.counts["fallback_multiway"] += 1
            a = super()._postflop(obs)
            self.last["guard"] = "reference: multiway (reads not used)"
            return a
        o = opp[0]
        name = obs.players[o]
        if self.reads.hands(name) < self.min_hands:
            self.counts["fallback_thin"] += 1
            a = super()._postflop(obs)
            self.last["guard"] = f"reference: thin evidence ({self.reads.hands(name)} < {self.min_hands} hands)"
            return a
        self.counts["ev"] += 1
        return self._ev_decision(obs, o, name)

    def _ev_decision(self, obs, o, name):
        r = ranges_for(obs, self.reads)[o]
        self._adjust_range(obs, o, name, r)
        p = r.probs()
        idx = list(p)
        wts = [p[i] for i in idx]
        dead = set(obs.hole) | set(obs.board)
        draws = self.rng.choices(idx, weights=wts, k=self.ev_samples)
        board_dead = frozenset(dead)
        st = r.strengths(obs.board, board_dead)
        stats = player_stats(self.reads, name)
        me = [ID[c] for c in obs.hole]
        outcomes, resp = [], []
        size_to = self._size_to(obs)
        extra = max(0, size_to - obs.my_bet - obs.to_call)  # chips the opponent must add to call our bet/raise
        for i in draws:
            h = combos()[i][0]
            rest = [c for c in DECK if c not in dead and c not in h]
            run = obs.board + self.rng.sample(rest, 5 - len(obs.board))
            b = [ID[c] for c in run]
            a, v = ev(me + b), ev([ID[h[0]], ID[h[1]]] + b)
            outcomes.append(1.0 if a < v else 0.5 if a == v else 0.0)
            raises = sum(1 for e in obs.history if e.street == obs.street and e.kind == "r") + 1
            resp.append(policy(st.get(i, 0.5), obs.street, extra, raises, stats))
        n = len(draws)
        eq = sum(outcomes) / n
        pot = obs.pot
        options = {}
        if obs.to_call == 0:
            options["check"] = eq * pot
        else:
            options["fold"] = 0.0
            options["call"] = eq * (pot + obs.to_call) - obs.to_call
        if obs.can_raise and extra > 0:
            risk = obs.to_call + extra
            val = 0.0
            for w, rp in zip(outcomes, resp):
                val += rp.get("f", 0.0) * pot + rp.get("c", 0.0) * (w * (pot + risk + extra) - risk) \
                    + rp.get("r", 0.0) * (-risk)
            options["bet"] = val / n
        best = max(options, key=options.get)
        self.last = {"street": obs.street, "why": f"ev:{best}", "eq": round(eq, 3),
                     "ev": {k: round(v / obs.bb, 2) for k, v in options.items()}, "opp_hands": self.reads.hands(name),
                     "styles": {k: round(v, 2) for k, v in self.reads.styles(name).items()}}
        if best == "bet":
            return Action(RAISE, size_to)
        if best in ("check", "call"):
            return Action(CALL)
        return Action(FOLD)

    def _adjust_range(self, obs, o, name, r) -> None:
        """Hook for subclasses (sizing interpretation); the basic EV candidate reads no sizes."""

    def _size_to(self, obs) -> int:
        if not obs.can_raise:
            return 0
        eff = min([obs.stacks[s] for s in range(obs.n_players) if obs.active[s] and s != obs.seat] or [0])
        if spr(min(obs.my_stack, eff), obs.pot) < 1.2:
            return bs.all_in(obs).amount
        return bs.bet(obs, SIZE).amount
