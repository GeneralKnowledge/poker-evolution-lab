"""Wrap any agent so every decision produces a thought record, and fill each record's review after the hand.

The wrapper never changes what the agent does: it calls agent.act(obs) first and records afterwards
(tests/test_thought.py checks actions are identical with and without it).
"""
from __future__ import annotations

from ..environment.observations import Obs, PublicResult
from ..strategy.equity import preflop_rank
from .record import STREETS, bb, record


class Thinking:
    def __init__(self, inner, sink: list | None = None, hand_tag=None):
        self.inner = inner
        self.sink = sink if sink is not None else []
        self.hand_tag = hand_tag  # callable -> dict (deck seed/index, rotation) for the current hand
        self._hand: list[tuple[dict, Obs]] = []
        self._start_chips: int | None = None
        self.hand_no = 0

    def __getattr__(self, k):
        return getattr(self.inner, k)

    @property
    def rng(self):
        return self.inner.rng

    def new_hand(self, seat, n):
        self.inner.new_hand(seat, n)
        self._hand = []
        self._start_chips = None

    def act(self, obs: Obs):
        a = self.inner.act(obs)
        if self._start_chips is None and obs.street == 0:
            self._start_chips = obs.my_stack + obs.my_bet  # only blinds are in before my first preflop action
        rec = record(self.inner, obs, a)
        rec["hand"] = {"no": self.hand_no, "decision": len(self._hand), **(self.hand_tag() if self.hand_tag else {})}
        invested = None if self._start_chips is None else self._start_chips - obs.my_stack
        rec["replay"]["invested_before"] = invested
        self._hand.append((rec, obs))
        return a

    def end_hand(self, result: PublicResult):
        before = {}
        model = getattr(self.inner, "model", None) or getattr(getattr(self.inner, "fb", None), "model", None)
        for rec, _ in self._hand:
            for o in rec["interpretation"].get("opponents", []):
                before.setdefault(o["name"], o["stats"])
        self.inner.end_hand(result)
        seat = self.inner.seat
        for rec, obs in self._hand:
            rec["review"] = review(rec, obs, result, seat, model, before)
            self.sink.append(rec)
        self._hand = []
        self.hand_no += 1


def _responses(result: PublicResult, obs: Obs, seat: int) -> list:
    """Opponent actions after this decision, up to my next action or the end of the street."""
    out = []
    for e in result.history[len(obs.history) + 1:]:
        if e.seat == seat or e.street != obs.street:
            break
        out.append(e)
    return out


def review(rec: dict, obs: Obs, result: PublicResult, seat: int, model, before: dict) -> dict:
    """Public information only. Keeps outcome, hindsight and expectation checks as separate labels."""
    payoff = result.payoffs[seat]
    showdown = any(s is not None for s in result.shown)
    rv: dict = {
        "outcome_bb": bb(payoff, result.bb),
        "outcome_note": "result of the whole hand; luck included; not a measure of decision quality",
        "showdown": showdown,
        "my_cards_shown": result.shown[seat] is not None,
        "shown": {result.players[s]: c for s, c in enumerate(result.shown) if c is not None and s != seat},
        "labels": {"decision_quality": "not assessed here (see poker/evaluation sanity checker)",
                   "outcome": "win" if payoff > 0 else "loss" if payoff < 0 else "even",
                   "strategic_regret": "not measured"},
    }
    inv = rec["replay"].get("invested_before")
    can_fold = rec["observation"]["legal"]["fold"]
    rv["counterfactual_fold_bb"] = (None if inv is None or not can_fold or rec["decision"]["action"] == "fold"
                                    else -bb(inv, result.bb))
    if rv["counterfactual_fold_bb"] is not None:
        rv["counterfactual_fold_note"] = ("exact: folding here would have lost only the chips already in "
                                          "(no later betting involved)")
    act = rec["decision"]["action"]
    if act in ("bet", "raise", "all-in"):
        resp = _responses(result, obs, seat)
        folds = sum(1 for e in resp if e.kind == "f")
        exp = rec["evaluation"].get("fold_estimate")
        rv["expectation_check"] = {"expected_fold_probability": exp, "opponents_responding": len(resp),
                                   "folded": folds, "all_folded": bool(resp) and folds == len(resp)}
    hindsight = []
    for o in rec["interpretation"].get("opponents", []):
        cards = rv["shown"].get(o["name"])
        if cards and "range_width" in o:
            pct = preflop_rank(cards)
            hindsight.append({"opponent": o["name"], "shown": cards, "preflop_percentile": round(pct, 3),
                              "estimated_range_width": o["range_width"],
                              "inside_estimated_range": pct >= 1 - o["range_width"] - 1e-9,
                              "note": "preflop range only; post-flop narrowing not checked"})
    if hindsight:
        rv["hindsight_range_check"] = hindsight
    if model is not None:
        changes = {}
        for o in rec["interpretation"].get("opponents", []):
            old = before.get(o["name"], o["stats"])
            new = model.get(o["name"])
            d = {k: {"before": old[k]["est"], "after": round(new.est(k), 3)} for k in ("vpip", "pfr", "agg",
                                                                                       "fold_to_bet")
                 if abs(new.est(k) - old[k]["est"]) >= 0.001}
            if d:
                changes[o["name"]] = d
        if changes:
            rv["opponent_model_updates"] = changes
    rv["street_reached"] = STREETS[max([e.street for e in result.history] or [0])]
    return rv
