"""Four separate labels for one decision. They are different measurements and are never combined.

  decision_quality       judged only from information available when acting (the checker's findings on the agent's
                         own beliefs, and a reference estimate built from public information + own cards)
  outcome                did the hand win or lose (bb)
  hindsight_opportunity  would the other action have done better against the cards actually revealed
  strategic_regret       one-street expected value given up relative to the better of call/fold under the
                         reference estimate (bb); not a hindsight quantity

Only `hindsight_opportunity` and `outcome` read hidden cards or results; they must never be used as a training
target for decision quality.
"""
from __future__ import annotations

import random

from ..environment.actions import CALL, FOLD, RAISE, Action
from ..environment.observations import HandRecord, Obs
from ..strategy.equity import equity, showdown_equity
from ..strategy.pot_odds import required_equity


def facing_bucket(obs: Obs) -> int:
    if obs.to_call <= 0:
        return 0
    f = obs.to_call / max(1, obs.pot)
    return 1 if f < 0.33 else 2 if f < 0.75 else 3 if f < 1.5 else 4


def reference_key(obs: Obs, rng: random.Random, samples: int = 48) -> tuple:
    """Public context + own cards only: (street, opponents in hand, facing bucket, equity-vs-random decile)."""
    n_opp = sum(obs.active) - 1
    e = equity(obs.hole, obs.board, max(1, n_opp), samples, rng)
    return (obs.street, min(n_opp, 3), facing_bucket(obs), min(9, int(e * 10)))


def info_labels(obs: Obs, action: Action, issues: list, reference_eq: float | None) -> dict:
    """Everything here is computable by the acting agent's side of the table (no hidden cards)."""
    price = required_equity(obs.to_call, obs.pot)
    out = {"checker": [f"{i.check}/{i.severity}" for i in issues], "price": price, "reference_eq": reference_eq}
    if reference_eq is not None and obs.to_call > 0 and action.kind in (CALL, FOLD):
        ev_call = (reference_eq * (obs.pot + obs.to_call) - obs.to_call) / obs.bb
        chosen = ev_call if action.kind == CALL else 0.0
        out["strategic_regret_bb"] = max(ev_call, 0.0) - chosen
    return out


def hindsight_labels(obs: Obs, action: Action, record: HandRecord, seat: int, rng: random.Random,
                     samples: int = 150) -> dict:
    """Reads hidden cards: for evaluation only."""
    holes = [record.hole[i] if obs.active[i] else None for i in range(obs.n_players)]
    eq = showdown_equity(holes, obs.board, samples, rng)[seat]
    price = required_equity(obs.to_call, obs.pot)
    opp = None
    if obs.to_call > 0 and action.kind == CALL:
        opp = eq < price
    elif obs.to_call > 0 and action.kind == FOLD:
        opp = eq > price
    return {"oracle_eq": eq, "hindsight_other_action_better": opp,
            "outcome_bb": record.allin_adjusted()[seat] / obs.bb}
