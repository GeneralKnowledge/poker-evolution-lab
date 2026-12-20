"""Decision sanity checker: a diagnostic layer, independent of any policy, that explains and never overrides.

`check(obs, action, receipt=None, total_chips=None)` returns `Issue`s. It reads only what the acting agent could
see (its `Obs`) and the agent's own decision receipt (poker.evaluation.receipts), never other players' cards or the
hand's outcome, so its assessment cannot depend on hidden information or on hindsight.

Five checks
  legal        invalid action kind, impossible sizing (below the minimum unless all-in, above the stack)
  state        pot, stacks, bets, to-call, street vs board, seat/active/button and betting-history consistency;
               chip conservation when the table total is known
  probability  impossible equities or prices, range widths outside (0, 1], policy probabilities that are not a
               distribution or put mass on illegal actions, numerical errors (NaN, inf)
  decision     the action contradicts the agent's OWN beliefs: calling with believed equity below the price,
               folding with believed equity above it (margin), a reported price that disagrees with the real one.
               Reference features that are not beliefs (e.g. equity vs random hands) are never used here.
  risk         sizing inconsistent with the stacks and context: raising beyond what any opponent can match,
               raising so that a stranded remainder below 10% of the resulting pot is left behind

Severity: "error" = impossible or illegal (a bug somewhere); "warning" = legal but internally inconsistent, to be
investigated (a genuine mistake, or a consideration the model is missing).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from ..environment.actions import CALL, FOLD, RAISE, Action
from ..environment.observations import Obs
from ..strategy.pot_odds import required_equity

BOARD_LEN = {0: 0, 1: 3, 2: 4, 3: 5}


@dataclass(frozen=True)
class Issue:
    check: str
    severity: str
    detail: str
    explanation: str = ""
    receipt: dict = field(default=None, compare=False, hash=False)


def _bad(x) -> bool:
    return x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x)))


def _legal(obs: Obs, a: Action) -> list[Issue]:
    out = []
    if a.kind not in (FOLD, CALL, RAISE):
        return [Issue("legal", "error", f"unknown action kind {a.kind!r}", "the engine cannot apply it")]
    if a.kind == FOLD and not obs.can_fold:
        out.append(Issue("legal", "error", "fold when checking is free", "the engine turns it into a check"))
    if a.kind == RAISE:
        allin = obs.my_bet + obs.my_stack
        if not obs.can_raise:
            out.append(Issue("legal", "error", "raise when raising is closed", "the engine turns it into a call"))
        elif _bad(float(a.amount)):
            out.append(Issue("legal", "error", f"raise amount {a.amount}", "not a number"))
        elif a.amount < obs.min_raise_to and a.amount < allin:
            out.append(Issue("legal", "error", f"raise to {a.amount} below minimum {obs.min_raise_to}",
                             "the engine clamps it up to the minimum"))
        elif a.amount > allin:
            out.append(Issue("legal", "warning", f"raise to {a.amount} above stack (all-in is {allin})",
                             "the engine clamps it to all-in"))
    return out


def _state(obs: Obs, total_chips: int | None) -> list[Issue]:
    out = []

    def e(d, x):
        out.append(Issue("state", "error", d, x))
    n = obs.n_players
    if not (len(obs.bets) == len(obs.stacks) == len(obs.active) == n):
        e("seat vectors have the wrong length", f"bets/stacks/active must have {n} entries")
        return out
    if not 0 <= obs.seat < n or not obs.active[obs.seat]:
        e(f"acting seat {obs.seat} is not an active player", "only a player holding cards can act")
    if obs.button != n - 1:
        e(f"button {obs.button}", f"seat {n - 1} is the button in this engine")
    if any(s < 0 for s in obs.stacks) or any(b < 0 for b in obs.bets) or obs.pot < 0:
        e("negative chips", "stacks, bets and pot cannot be negative")
    if obs.my_bet != obs.bets[obs.seat] or obs.my_stack != obs.stacks[obs.seat]:
        e("own bet or stack differs from the table vectors", "my_bet/my_stack must equal bets/stacks[seat]")
    if obs.pot < sum(obs.bets):
        e(f"pot {obs.pot} smaller than the bets on the table {sum(obs.bets)}", "the pot includes this street's bets")
    expect = min(max(obs.bets) - obs.my_bet, obs.my_stack)
    if obs.to_call != expect:
        e(f"to_call {obs.to_call}, expected {expect}", "to_call = highest bet - own bet, capped by own stack")
    if BOARD_LEN.get(obs.street) != len(obs.board):
        e(f"street {obs.street} with {len(obs.board)} board cards", "preflop 0, flop 3, turn 4, river 5")
    cards = list(obs.hole) + list(obs.board)
    if len(obs.hole) != 2 or len(set(cards)) != len(cards):
        e(f"cards {cards}", "two distinct hole cards and no duplicate with the board")
    streets = [ev.street for ev in obs.history]
    if streets != sorted(streets) or (streets and streets[-1] > obs.street):
        e("betting history out of street order", "events must be ordered and not from a later street")
    folded = {ev.seat for ev in obs.history if ev.kind == FOLD}
    if any(obs.active[s] for s in folded):
        e("a player who folded is still active", "a fold ends that player's hand")
    if total_chips is not None and sum(obs.stacks) + obs.pot != total_chips:
        e(f"chips not conserved: stacks {sum(obs.stacks)} + pot {obs.pot} != {total_chips}",
          "chips can only move between stacks and the pot")
    return out


def _probability(obs: Obs, r: dict) -> list[Issue]:
    out = []
    beliefs = [("eq", r.get("eq"))]
    if r.get("kind") == "router":
        beliefs.append(("fallback eq", (r.get("fallback") or {}).get("eq")))
    for name, v in beliefs + [("req", r.get("req")), ("equity_random", r.get("equity_random"))]:
        if v is None:
            continue
        if _bad(float(v)) or not 0.0 <= float(v) <= 1.0:
            out.append(Issue("probability", "error", f"{name} = {v}", "an equity or price must lie in [0, 1]", r))
    for w in r.get("widths") or []:
        if _bad(float(w)) or not 0.0 < float(w) <= 1.0:
            out.append(Issue("probability", "error", f"range width {w}", "a range is a fraction of hands in (0, 1]",
                             r))
    p = r.get("policy")
    if p is not None:
        if any(_bad(float(q)) or q < 0 for q in p) or abs(sum(p) - 1.0) > 1e-3:
            out.append(Issue("probability", "error", f"policy {p}", "action probabilities must form a distribution",
                             r))
        legal = r.get("legal") or [True] * len(p)
        mass = sum(q for q, ok in zip(p, legal) if not ok)
        if mass > 1e-6:
            out.append(Issue("probability", "error", f"{mass:.3g} probability on illegal actions",
                             "the policy must give illegal actions zero probability", r))
    return out


def _decision(obs: Obs, a: Action, r: dict, margin: float) -> list[Issue]:
    out = []
    belief = r.get("eq")
    own_req = r.get("req")
    if r.get("kind") == "router" and r.get("choice") == "ex":
        fb = r.get("fallback") or {}
        belief, own_req = fb.get("eq"), fb.get("req")
    if belief is None:
        return out
    price = required_equity(obs.to_call, obs.pot)
    if own_req is not None and abs(float(own_req) - price) > 0.01:
        out.append(Issue("decision", "warning", f"agent's price {own_req} != real price {price:.3f}",
                         "the agent computed the call threshold from a different pot or bet", r))
    why = str(r.get("why", "") or (r.get("fallback") or {}).get("why", ""))
    if a.kind == CALL and obs.to_call > 0 and belief < price - margin:
        out.append(Issue("decision", "warning",
                         f"call with believed equity {belief:.2f} below price {price:.2f} (margin {margin})",
                         f"the agent's own estimate says fold; stated reason: {why or 'none'}", r))
    if a.kind == FOLD and obs.can_fold and belief >= price + margin:
        out.append(Issue("decision", "warning",
                         f"fold with believed equity {belief:.2f} above price {price:.2f} (margin {margin})",
                         f"the agent's own estimate says call; stated reason: {why or 'none'}", r))
    return out


def _risk(obs: Obs, a: Action) -> list[Issue]:
    out = []
    if a.kind != RAISE or not obs.can_raise:
        return out
    allin = obs.my_bet + obs.my_stack
    to = min(max(a.amount, obs.min_raise_to), allin)
    opp = [obs.bets[i] + obs.stacks[i] for i in range(obs.n_players) if obs.active[i] and i != obs.seat]
    cover = max(opp) if opp else 0
    if opp and to > cover and cover >= obs.min_raise_to:
        out.append(Issue("risk", "warning", f"raise to {to} beyond the largest opposing stack {cover}",
                         "chips above what any opponent can match are returned; sizing ignores the effective stack"))
    left = allin - to
    pot_after = obs.pot + (to - obs.my_bet)
    if 0 < left < 0.1 * pot_after:
        out.append(Issue("risk", "warning", f"raise leaves {left} behind with a pot of {pot_after}",
                         "a stranded remainder below 10% of the pot: committed in practice but not all-in"))
    return out


def check(obs: Obs, action: Action, receipt: dict | None = None, total_chips: int | None = None,
          margin: float = 0.05) -> list[Issue]:
    r = dict(receipt or {})
    out = _legal(obs, action) + _state(obs, total_chips) + _probability(obs, r) + _risk(obs, action)
    out += _decision(obs, action, r, margin)
    return out
