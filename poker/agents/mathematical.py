"""E1-A: the mathematical agent.

Explainable decisions from public information and its own cards:
- preflop hand-strength table and position-aware opening ranges,
- Monte Carlo equity against *estimated opponent ranges* (not random hands),
- pot odds, stack-to-pot ratio and the number of opponents,
- discrete bet sizes,
- opponent tendencies with uncertainty (OpponentModel), used to
  narrow ranges, choose bluff frequencies and thin value bets.
"""
from __future__ import annotations

from ..environment.actions import CALL, FOLD, Action
from ..environment.observations import Obs, PublicResult
from ..strategy import bet_sizing as bs
from ..strategy.equity import preflop_rank
from ..strategy.pot_odds import required_equity, spr
from ..strategy.ranges import OPEN_WIDTH_6, equity_vs_ranges, seat_name
from .base import Agent, check_or_fold
from .opponent_model import OpponentModel


class MathematicalAgent(Agent):
    name = "mathematical"

    # Defaults tuned on dev seeds 1000-1002 against the E1 table (results/m1_dev_tuning.md).
    DEFAULTS = {
        "open_scale": 1.6,     # multiplies the position opening widths
        "value_hu": 0.50,      # equity to bet for value heads-up
        "value_step": 0.08,    # extra equity per additional opponent
        "cbet": 0.35,          # base continuation-bet frequency as preflop aggressor
        "semi": 0.15,          # extra bluff frequency with some equity (draws)
        "call_margin": -0.03,    # equity above pot odds required to call
        "raise_hu": 0.75,      # equity to raise for value heads-up
        "bet_frac": 1.0,       # value bet size (pot fraction)
        "exploit": 1.0,        # 0 = ignore opponent statistics, 1 = full adjustment
        "narrow": 0.5,         # 0 = opponents' bets do not narrow their range, 1 = full narrowing
        "position": 0.0,       # 0 = E1-A (no extra positional play); 1 = much looser/bluffier late, tighter early
    }

    def __init__(self, seed: int = 0, samples: int = 150, adapt: bool = True, params: dict | None = None,
                 trace: bool = False):
        super().__init__(seed)
        self.trace = trace  # keep the rng state before each decision (for decision counterfactuals)
        self.last_rng_state = None
        self.last_est: dict = {}
        self.p = {**self.DEFAULTS, **(params or {})}
        self.samples = samples
        self.adapt = adapt  # False = same agent with the opponent model frozen at priors
        self.model = OpponentModel()
        self.last: dict = {}

    def end_hand(self, result: PublicResult) -> None:
        if self.adapt:
            self.model.update(result)

    def explain(self) -> dict:
        return dict(self.last)

    # ------------------------------------------------------------------
    def _ranges(self, obs: Obs) -> tuple[list[float], list[float]]:
        """Estimated range of each live opponent: preflop width + post-flop board narrowing."""
        pre = [e for e in obs.history if e.street == 0]
        raisers = [e.seat for e in pre if e.kind == "r"]
        widths, keeps = [], []
        for s in range(obs.n_players):
            if s == obs.seat or not obs.active[s]:
                continue
            name = obs.players[s]
            raised = s in raisers
            reraised = raised and raisers.index(s) >= 1
            w = self.model.preflop_width(name, raised, reraised)
            if s == 1 and not any(e.seat == s and (e.kind == "r" or e.to_call > 0) for e in pre):
                w = 1.0  # big blind checked its option: any hand
            agg = self.model.get(name).est("agg")
            keep = 1.0
            for e in obs.history:
                if e.street >= 1 and e.seat == s:
                    if e.kind == "r":
                        keep *= min(0.8, max(0.3, 0.30 + 0.5 * agg))
                    elif e.kind == "c" and e.to_call > 0:
                        keep *= 0.75
            widths.append(max(0.02, w))
            keep = 1.0 - self.p["narrow"] * (1.0 - keep)
            keeps.append(max(0.05, keep))
        return widths, keeps

    # ------------------------------------------------------------------
    # The decision is split into two steps so that a thought record can show exactly what was used,
    # and a decision counterfactual can re-run step 2 with one estimate changed:
    #   _estimate(obs)              -> what the agent believes (equity, ranges, opponent tendencies)
    #   _decide(obs, est, draw)     -> the action, from those beliefs only
    # `draw` supplies uniform random numbers; live play passes self.rng.random, called lazily in the
    # same order as before the split, so actions are bit-identical (tests/test_m2_population.py).
    # Every rule test that was evaluated is appended to self.last["rules"] in evaluation order.

    def act(self, obs: Obs) -> Action:
        if self.trace:
            self.last_rng_state = self.rng.getstate()  # lets a counterfactual reuse the same MC samples
        est = self._estimate(obs)
        self.last_est = est
        return self._decide(obs, est, self.rng.random)

    def _estimate(self, obs: Obs) -> dict:
        est: dict = {"street": obs.street}
        if obs.street == 0:
            est["rank"] = preflop_rank(obs.hole)
            raises = [e for e in obs.street_events() if e.kind == "r"]
            if not raises:
                return est
            widths, _ = self._ranges(obs)
            est["widths"] = widths
            est["eq"] = equity_vs_ranges(obs.hole, [], widths, self.samples, self.rng)
            est["req"] = required_equity(obs.to_call, obs.pot)
            villain = obs.players[raises[-1].seat]
            est["villain"] = villain
            est["villain_fold_to_3bet"] = self.model.get(villain).est("fold_to_3bet")
            return est
        widths, keeps = self._ranges(obs)
        est["widths"], est["keeps"] = widths, keeps
        est["eq"] = equity_vs_ranges(obs.hole, obs.board, widths, self.samples, self.rng, keeps)
        est["req"] = required_equity(obs.to_call, obs.pot)
        eff = min([obs.stacks[s] for s in range(obs.n_players) if obs.active[s] and s != obs.seat] or [0])
        est["spr"] = spr(min(obs.my_stack, eff), obs.pot)
        opp_seats = [s for s in range(obs.n_players) if s != obs.seat and obs.active[s]]
        fold_est = min(self.model.get(obs.players[s]).est("fold_to_bet") for s in opp_seats) if self.adapt \
            else 0.45
        est["fold_est_raw"] = fold_est
        est["fold_est"] = 0.45 + self.p["exploit"] * (fold_est - 0.45)
        return est

    def _decide(self, obs: Obs, est: dict, draw) -> Action:
        return self._preflop(obs, est, draw) if obs.street == 0 else self._postflop(obs, est, draw)

    @staticmethod
    def _rule(rules: list, name: str, passed: bool, kind: str = "action", **values) -> bool:
        """kind: "action" (passing chooses the action), "gate" (passing only allows the next test),
        "sizing" (passing changes the size of an action already chosen)."""
        rules.append({"rule": name, "kind": kind, "passed": bool(passed), **values})
        return passed

    def _preflop(self, obs: Obs, est: dict, draw) -> Action:
        r = est["rank"]
        pos = seat_name(obs.seat, obs.n_players)
        pre = obs.street_events()
        raises = [e for e in pre if e.kind == "r"]
        limpers = [e for e in pre if e.kind == "c" and e.to_call > 0]
        rules: list = []
        self.last = {"street": 0, "rank": round(r, 3), "pos": pos, "raises": len(raises), "rules": rules}
        if not raises:
            pf = (obs.position() - 0.5) * 2  # -1 first to act post-flop .. +1 button
            width = min(1.0, OPEN_WIDTH_6.get(pos, 0.25) * self.p["open_scale"] * (1 + 0.5 * self.p["position"] * pf))
            if limpers:
                width *= 0.6
            if pos == "BB":
                width = 0.15  # raise the option with the top 15%
            if self._rule(rules, "open", r >= 1 - width, rank=r, threshold=1 - width, open_width=width):
                self.last["why"] = "open"
                return bs.open_raise(obs, 2.5 if pos != "SB" else 3.0)
            self.last["why"] = "outside opening range"
            return check_or_fold(obs)
        widths, eq, req = est["widths"], est["eq"], est["req"]
        villain = est["villain"]
        self.last.update(eq=round(eq, 3), req=round(req, 3), widths=[round(w, 3) for w in widths])
        hu_value = len(raises) < 4 and eq >= 0.58 and len(widths) == 1
        multi_value = eq >= 0.5 and len(widths) >= 2 and r > 0.97
        if self._rule(rules, "value re-raise", hu_value or multi_value, eq=eq, threshold=0.58 if len(widths) == 1
                      else 0.5, n_opp=len(widths), raises=len(raises), rank=r):
            self.last["why"] = "value re-raise"
            if len(raises) >= 3 or obs.my_stack + obs.my_bet <= 25 * obs.bb:
                return bs.all_in(obs)
            return bs.three_bet(obs, 3.0 if obs.position() >= 0.8 else 3.5)
        if self.adapt and len(raises) == 1 and 0.72 <= r < 0.88 and obs.position() >= 0.6:
            f = est["villain_fold_to_3bet"]
            self._rule(rules, "light 3-bet spot", True, "gate", rank=r, villain=villain, villain_fold_to_3bet=f)
            if f > 0.6:
                u = draw()
                self.last["draw"] = u
                if self._rule(rules, "light 3-bet", u < (f - 0.6) * 2, draw=u, probability=(f - 0.6) * 2):
                    self.last["why"] = f"light 3-bet (villain folds to 3-bets {f:.2f})"
                    return bs.three_bet(obs)
        implied = 0.03 if (obs.hole[0][0] == obs.hole[1][0] or obs.hole[0][1] == obs.hole[1][1]) \
            and obs.to_call <= 0.06 * (obs.my_stack + obs.my_bet) else 0.0
        margin = 0.0 if obs.position() >= 0.8 else 0.03
        if self._rule(rules, "pot odds call", eq + implied >= req + margin, eq=eq, implied=implied,
                      threshold=req + margin, req=req, margin=margin):
            self.last["why"] = "pot odds call"
            return Action(CALL)
        self.last["why"] = "equity below price"
        return Action(FOLD)

    def _postflop(self, obs: Obs, est: dict, draw) -> Action:
        widths, keeps, eq, req = est["widths"], est["keeps"], est["eq"], est["req"]
        n_opp = len(widths)
        ratio, fold_est = est["spr"], est["fold_est"]
        P = self.p
        rules: list = []
        self.last = {"street": obs.street, "eq": round(eq, 3), "req": round(req, 3), "spr": round(ratio, 2),
                     "n_opp": n_opp, "fold_est": round(fold_est, 3), "widths": [round(w, 3) for w in widths],
                     "keeps": [round(k, 2) for k in keeps], "rules": rules}
        last_street = obs.street == 3
        if obs.to_call == 0:
            vthr = P["value_hu"] + P["value_step"] * (n_opp - 1)
            vthr -= max(0.0, 0.45 - fold_est) * 0.4  # thinner value against players who do not fold
            if self._rule(rules, "value bet", eq >= vthr, eq=eq, threshold=vthr, fold_est=fold_est, n_opp=n_opp):
                self.last["why"] = "value bet"
                if self._rule(rules, "shove (low SPR)", ratio < 1.2, "sizing", spr=ratio, threshold=1.2):
                    return bs.all_in(obs)
                return bs.bet(obs, P["bet_frac"])
            pre_aggressor = [e.seat for e in obs.history if e.street == 0 and e.kind == "r"][-1:] == [obs.seat]
            if self._rule(rules, "bluff spot", n_opp == 1 and eq < 0.45, "gate", n_opp=n_opp, eq=eq, threshold=0.45):
                p = max(0.0, (fold_est - 0.40) * 2.5)
                parts = {"fold_equity": p}
                if pre_aggressor and obs.street == 1:
                    p += P["cbet"]
                    parts["continuation"] = P["cbet"]
                if not last_street and eq > 0.3:
                    p += P["semi"]  # semi-bluff with outs
                    parts["semi_bluff"] = P["semi"]
                p *= 1 + 0.5 * P["position"] * (obs.position() - 0.5) * 2
                u = draw()
                self.last["draw"] = u
                if self._rule(rules, "bluff", u < min(0.7, p), draw=u, probability=min(0.7, p), parts=parts,
                              fold_est=fold_est):
                    self.last["why"] = "bluff / continuation bet"
                    return bs.bet(obs, 0.5)
            self.last["why"] = "check"
            return Action(CALL)
        rthr = P["raise_hu"] + 0.07 * (n_opp - 1)
        if self._rule(rules, "value raise", eq >= rthr, eq=eq, threshold=rthr, n_opp=n_opp):
            self.last["why"] = "value raise"
            if self._rule(rules, "shove (low SPR)", ratio < 2, "sizing", spr=ratio, threshold=2):
                return bs.all_in(obs)
            return bs.bet(obs, 1.0)
        margin = P["call_margin"] + (0.02 if last_street else 0.0) + 0.03 * (n_opp - 1)
        if self._rule(rules, "pot odds call", eq >= req + margin, eq=eq, threshold=req + margin, req=req,
                      margin=margin):
            self.last["why"] = "pot odds call"
            return Action(CALL)
        self.last["why"] = "equity below price"
        return Action(FOLD)
