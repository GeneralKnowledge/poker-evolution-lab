"""Decision sanity checker: rules every decision must satisfy, checked from what the acting agent could see.

`check(obs, action, info)` returns a list of `Issue`s. It reads only the `Obs` the agent received and the agent's
own reported reasoning (`info`, e.g. MathematicalAgent.last), never other players' cards, so it can run live as a
supervisor without leaking hidden information.

Checks
  legality        fold when checking is free; raise when raising is closed; raise below the legal minimum
                  (unless all-in); raise above the stack
  effective stack raise bigger than the largest stack an opponent still in the hand can match (wasted chips)
  pot odds        with a reported equity estimate: fold with estimate >= price + margin, call with estimate
                  < price - margin ("inconsistent with own estimate")
  range           reported equity outside [0, 1] or a reported range width outside (0, 1]
  information     the observation exposes cards other than the agent's own hole cards and the board
"""
from __future__ import annotations

from dataclasses import dataclass

from ..environment.actions import CALL, FOLD, RAISE, Action
from ..environment.observations import Obs
from ..strategy.pot_odds import required_equity


@dataclass(frozen=True)
class Issue:
    check: str
    severity: str  # "error" = the engine must correct it; "warning" = legal but inconsistent
    detail: str


def _known_cards(obs: Obs) -> set[str]:
    return set(obs.hole) | set(obs.board)


def check(obs: Obs, action: Action, info: dict | None = None, margin: float = 0.05) -> list[Issue]:
    info = info or {}
    out: list[Issue] = []
    # information boundary: the observation itself
    if len(obs.hole) != 2 or len(set(obs.hole)) != 2:
        out.append(Issue("information", "error", f"hole cards {obs.hole}"))
    extra = {c for e in obs.history for c in getattr(e, "cards", []) or []} - _known_cards(obs)
    if extra:
        out.append(Issue("information", "error", f"history exposes cards {sorted(extra)}"))
    # legality
    if action.kind == FOLD and not obs.can_fold:
        out.append(Issue("legality", "error", "fold when checking is free"))
    if action.kind == RAISE:
        if not obs.can_raise:
            out.append(Issue("legality", "error", "raise when raising is closed"))
        else:
            allin = obs.my_bet + obs.my_stack
            if action.amount < obs.min_raise_to and action.amount < allin:
                out.append(Issue("legality", "error", f"raise to {action.amount} below minimum {obs.min_raise_to}"))
            if action.amount > allin:
                out.append(Issue("legality", "warning", f"raise to {action.amount} above stack (all-in {allin})"))
            # effective stack: the most any opponent still in the hand can put in
            opp = [obs.bets[i] + obs.stacks[i] for i in range(obs.n_players) if obs.active[i] and i != obs.seat]
            cover = max(opp) if opp else 0
            if opp and min(action.amount, allin) > cover > obs.min_raise_to:
                out.append(Issue("effective_stack", "warning",
                                 f"raise to {min(action.amount, allin)} exceeds the largest opposing stack {cover}"))
    # the agent's own reasoning
    eq = info.get("eq")
    if eq is not None:
        if not 0.0 <= eq <= 1.0:
            out.append(Issue("range", "error", f"equity estimate {eq}"))
        price = required_equity(obs.to_call, obs.pot)
        if action.kind == FOLD and obs.can_fold and eq >= price + margin:
            out.append(Issue("pot_odds", "warning", f"fold with own equity {eq:.2f} >= price {price:.2f} + {margin}"))
        if action.kind == CALL and obs.to_call > 0 and eq < price - margin and not info.get("bluff_catch"):
            out.append(Issue("pot_odds", "warning", f"call with own equity {eq:.2f} < price {price:.2f} - {margin}"))
    for w in info.get("widths", []) or []:
        if not 0.0 < w <= 1.0:
            out.append(Issue("range", "error", f"range width {w}"))
    return out
