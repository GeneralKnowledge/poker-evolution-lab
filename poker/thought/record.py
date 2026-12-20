"""Thought record v1: five stages per decision, built from the acting agent's Obs and its own internals.

Stages
  observation     what the agent could see (own cards, board, pot, stacks, betting, legal actions)
  interpretation  what it believed: hand strength / equity, opponent ranges, opponent tendencies + confidence
  evaluation      what it weighed: price, thresholds, every rule it tested (E1-A) or its action probabilities (PPO)
  decision        the action, its size, the rule that fired, any random draw
  review          filled after the hand from public information only (outcome, fold expectations met?,
                  shown hands vs estimated ranges, opponent-model changes)

`annotations` holds numbers the recorder derived afterwards for readability (pot-odds ratio, call EV ignoring
future betting, Monte Carlo standard error, feature sensitivities). The agent did NOT use them; explanations
must say so if they mention them.

Information boundary: only `Obs` (own hole cards + public information), the agent's own state and, in review,
`PublicResult` (cards shown at showdown). Other players' hidden cards never enter a record.
"""
from __future__ import annotations

import math
from dataclasses import asdict

import numpy as np

from ..environment.actions import CALL, FOLD, RAISE, Action
from ..environment.observations import Event, Obs
from ..strategy.ranges import seat_name

SCHEMA = "thought-v1"
STREETS = ["preflop", "flop", "turn", "river"]
STATS = ("vpip", "pfr", "agg", "fold_to_bet", "fold_to_3bet", "wtsd", "cbet")


def _r(x, k=4):
    return None if x is None else round(float(x), k)


def bb(chips: int, obs_or_bb) -> float:
    b = obs_or_bb if isinstance(obs_or_bb, (int, float)) else obs_or_bb.bb
    return round(chips / b, 2)


def action_label(obs: Obs, a: Action) -> str:
    if a.kind == FOLD:
        return "fold"
    if a.kind == CALL:
        return "check" if obs.to_call == 0 else "call"
    if a.kind == RAISE and a.amount >= obs.max_raise_to:
        return "all-in"
    return "bet" if obs.to_call == 0 and max(obs.bets) == 0 else "raise"


def describe_event(e: Event, obs: Obs) -> str:
    who = f"{seat_name(e.seat, obs.n_players)}" + (" (me)" if e.seat == obs.seat else "")
    if e.kind == "f":
        return f"{who} folds"
    if e.kind == "c":
        return f"{who} checks" if e.to_call == 0 else f"{who} calls {bb(e.amount, obs)}bb"
    return f"{who} {'bets' if e.to_call == 0 else 'raises to'} {bb(e.amount, obs)}bb"


def observation(obs: Obs) -> dict:
    return {
        "street": STREETS[obs.street], "position": seat_name(obs.seat, obs.n_players), "seat": obs.seat,
        "hole": list(obs.hole), "board": list(obs.board),
        "pot_bb": bb(obs.pot, obs), "to_call_bb": bb(obs.to_call, obs), "my_stack_bb": bb(obs.my_stack, obs),
        "players_in_hand": obs.n_active,
        "betting": {s: [describe_event(e, obs) for e in obs.history if e.street == k]
                    for k, s in enumerate(STREETS) if k <= obs.street},
        "legal": {"fold": bool(obs.can_fold and obs.to_call > 0), "check_or_call": True,
                  "raise": bool(obs.can_raise),
                  "raise_range_bb": [bb(obs.min_raise_to, obs), bb(obs.max_raise_to, obs)] if obs.can_raise
                  else None},
    }


def raw_obs(obs: Obs) -> dict:
    """The full Obs (own seat's view only), so a decision can be replayed offline."""
    return asdict(obs)


def obs_from_raw(d: dict) -> Obs:
    d = dict(d)
    d["history"] = [Event(**e) for e in d["history"]]
    return Obs(**d)


def _opp_seats(obs: Obs) -> list[int]:
    return [s for s in range(obs.n_players) if s != obs.seat and obs.active[s]]


def opponent_stats(model, name: str) -> dict:
    ps = model.get(name)
    return {"hands_seen": ps.hands,
            **{k: {"est": _r(ps.est(k), 3), "confidence": _r(ps.confidence(k), 3)} for k in STATS}}


def confidence_label(c: float) -> str:
    return "low" if c < 0.3 else "medium" if c < 0.7 else "high"


def _annotations(obs: Obs, eq: float | None, samples: int | None) -> dict:
    out: dict = {"note": "derived by the recorder for readability; not used by the agent"}
    if obs.to_call > 0:
        out["pot_odds"] = f"{round(obs.pot / obs.to_call, 2)}:1"
        if eq is not None:
            out["call_ev_bb_no_future_betting"] = round((eq * (obs.pot + obs.to_call) - obs.to_call) / obs.bb, 2)
    if eq is not None and samples:
        out["equity_mc_stderr"] = round(math.sqrt(max(eq * (1 - eq), 1e-9) / samples), 3)
    return out


# ---------------------------------------------------------------------------- E1-A (rule-based)

def e1a_record(agent, obs: Obs, action: Action) -> dict:
    """Record for MathematicalAgent (E1-A) and its genome variants. Call right after agent.act(obs)."""
    last = agent.last or {}
    est = agent.last_est or {}
    opp = _opp_seats(obs)
    pre_raisers = [e.seat for e in obs.history if e.street == 0 and e.kind == "r"]
    widths, keeps = est.get("widths"), est.get("keeps")
    opponents = []
    for i, s in enumerate(opp):
        name = obs.players[s]
        raised = s in pre_raisers
        o = {"seat": s, "position": seat_name(s, obs.n_players), "name": name,
             "stats": opponent_stats(agent.model, name)}
        if widths is not None:
            o["range_width"] = _r(widths[i], 3)
            pre = [e for e in obs.history if e.street == 0]
            bb_any = s == 1 and not any(e.seat == s and (e.kind == "r" or e.to_call > 0) for e in pre)
            o["range_source"] = ("big blind without a voluntary preflop action: any hand (E1-A rule)" if bb_any
                                 else "pfr (raised preflop)" + (", x0.4 re-raised" if pre_raisers.index(s) >= 1
                                                                else "") if raised
                                 else "vpip (did not raise preflop)")
            conf = o["stats"]["pfr" if raised else "vpip"]["confidence"]
            o["range_confidence"] = confidence_label(conf)
        if keeps is not None:
            o["postflop_keep"] = _r(keeps[i], 3)
        opponents.append(o)
    used = []
    if widths is not None:
        used += ["vpip/pfr -> preflop range width"]
    if keeps is not None:
        used += ["agg -> post-flop narrowing (keep)"]
    if "fold_est" in est:
        used += ["fold_to_bet (lowest among live opponents) -> fold estimate"]
    if any(r["rule"] == "light 3-bet spot" for r in last.get("rules", [])):
        used += ["fold_to_3bet of the raiser"]
    hand: dict = {}
    if "rank" in est:
        hand["preflop_percentile"] = _r(est["rank"], 3)
    if "eq" in est:
        hand["equity"] = _r(est["eq"], 3)
        hand["equity_method"] = (f"Monte Carlo, {agent.samples} samples, vs estimated ranges"
                                 + (" with post-flop narrowing" if keeps is not None else ""))
    evaluation = {"rules_tested": [{k: (_r(v) if isinstance(v, float) else v) for k, v in r.items()}
                                   for r in last.get("rules", [])]}
    if "req" in est:
        evaluation["required_equity"] = _r(est["req"], 3)
    if "fold_est" in est:
        evaluation["fold_estimate"] = _r(est["fold_est"], 3)
        evaluation["fold_estimate_raw"] = _r(est["fold_est_raw"], 3)
    if "spr" in est:
        evaluation["spr"] = _r(est["spr"], 2)
    fired = next((r["rule"] for r in reversed(last.get("rules", [])) if r["passed"] and r["kind"] == "action"), None)
    return {
        "schema": SCHEMA, "agent": {"kind": "e1a", "name": agent.name, "params": dict(agent.p),
                                    "adapt": agent.adapt, "samples": agent.samples},
        "observation": observation(obs),
        "interpretation": {"hand": hand, "opponents": opponents, "statistics_used": used},
        "evaluation": evaluation,
        "decision": {"action": action_label(obs, action), "amount_bb": bb(action.amount, obs)
                     if action.kind == RAISE else None, "reason": last.get("why"), "rule_fired": fired,
                     "random_draw": _r(last.get("draw")) if "draw" in last else None},
        "annotations": _annotations(obs, est.get("eq"), agent.samples),
        "replay": {"obs": raw_obs(obs), "est": {k: v for k, v in est.items()}},
    }


# ---------------------------------------------------------------------------- PPO / neural

def neural_policy(agent, x: np.ndarray, obs: Obs):
    from ..agents.neural import forward, legal_mask
    mask = legal_mask(obs)
    logits, v = forward(agent.w, x[None])
    logits = np.where(mask, logits[0], -1e9)
    p = np.exp(logits - logits.max())
    p /= p.sum()
    return p, float(v[0]), mask


FEATURE_GROUPS = {
    "hand strength": ["preflop_rank", "equity_random", "hand_category", "flush_draw", "straight_draw"],
    "board texture": ["board_paired", "board_monotone"],
    "street": ["street_pre", "street_flop", "street_turn", "street_river"],
    "position": ["position", "aggressor_acts_after_me"],
    "price and stacks": ["log_pot_bb", "log_to_call_bb", "pot_odds", "log_spr", "log_eff_stack_bb", "facing_bet",
                         "can_raise", "active_share"],
    "betting so far": ["raises_this_street", "raises_preflop", "i_was_pre_aggressor", "my_raises_this_hand"],
    "opponent tendencies": ["opp_vpip_mean", "opp_pfr_mean", "opp_agg_mean", "opp_fold_to_bet_min",
                            "opp_fold_to_bet_mean", "opp_confidence_mean", "aggr_agg", "aggr_fold_to_bet",
                            "aggr_confidence"],
}


def neural_sensitivity(agent, x: np.ndarray, obs: Obs, a: int) -> list[dict]:
    """Occlusion: set each feature group to its training mean and see how P(chosen action) changes.

    A post-hoc probe of the network, not something the network computed while deciding."""
    from ..representation.features import NAMES
    p0, _, _ = neural_policy(agent, x, obs)
    out = []
    for g, names in FEATURE_GROUPS.items():
        z = x.copy()
        for n in names:
            z[NAMES.index(n)] = agent.w["mu"][NAMES.index(n)]
        p, _, _ = neural_policy(agent, z, obs)
        out.append({"group": g, "p_chosen_if_average": _r(p[a], 3), "delta": _r(p[a] - p0[a], 3)})
    out.sort(key=lambda d: d["delta"])
    return out


def neural_record(agent, obs: Obs, action: Action, sensitivity: bool = True) -> dict:
    from ..agents.neural import ACTIONS
    from ..representation.features import NAMES
    x = agent.last_x
    p, v, mask = neural_policy(agent, x, obs)
    a = int(p.argmax()) if agent.greedy else None
    f = {n: _r(x[i], 3) for i, n in enumerate(NAMES)}
    opp = _opp_seats(obs)
    rec = {
        "schema": SCHEMA, "agent": {"kind": "neural", "name": agent.name, "greedy": agent.greedy,
                                    "equity_samples": agent.fb.samples},
        "observation": observation(obs),
        "interpretation": {
            "hand": {"preflop_percentile": f["preflop_rank"], "equity_vs_random_hands": f["equity_random"],
                     "equity_note": "vs random hands (not estimated ranges); the network adjusts for opponents "
                                    "only through its learned weights",
                     "made_hand_category": int(round(f["hand_category"] * 8)),
                     "flush_draw": bool(f["flush_draw"]), "straight_draw": bool(f["straight_draw"])},
            "opponents": [{"seat": s, "position": seat_name(s, obs.n_players), "name": obs.players[s],
                           "stats": opponent_stats(agent.fb.model, obs.players[s])} for s in opp],
            "features": f,
            "statistics_used": ["mean vpip/pfr/agg, min and mean fold_to_bet, mean vpip confidence of live "
                                "opponents; agg/fold_to_bet/confidence of the last aggressor"],
        },
        "evaluation": {"action_probabilities": {ACTIONS[k]: _r(p[k], 3) for k in range(len(ACTIONS)) if mask[k]},
                       "value_estimate_bb": _r(v, 2),
                       "value_note": "critic's estimate of the hand's remaining payoff for this agent"},
        "decision": {"action": action_label(obs, action), "amount_bb": bb(action.amount, obs)
                     if action.kind == RAISE else None,
                     "policy_action": ACTIONS[a] if a is not None else None,
                     "selection": "greedy (most probable legal action)" if agent.greedy else "sampled"},
        "annotations": {**_annotations(obs, None, None)},
        "replay": {"obs": raw_obs(obs), "features": [float(v_) for v_ in x]},
    }
    if sensitivity and a is not None:
        rec["annotations"]["sensitivity"] = neural_sensitivity(agent, x, obs, a)
        rec["annotations"]["sensitivity_note"] = ("occlusion probe: chosen-action probability if a feature group "
                                                  "were set to its training average; computed afterwards")
    return rec


def record(agent, obs: Obs, action: Action) -> dict:
    from ..agents.mathematical import MathematicalAgent
    from ..agents.neural import NeuralAgent
    if isinstance(agent, MathematicalAgent):
        return e1a_record(agent, obs, action)
    if isinstance(agent, NeuralAgent):
        return neural_record(agent, obs, action)
    return {"schema": SCHEMA, "agent": {"kind": "other", "name": agent.name},
            "observation": observation(obs), "interpretation": {}, "evaluation": {},
            "decision": {"action": action_label(obs, action), "amount_bb": bb(action.amount, obs)
                         if action.kind == RAISE else None, "agent_explain": agent.explain()},
            "annotations": {}, "replay": {"obs": raw_obs(obs)}}


def view(rec: dict, observer: str = "self") -> dict:
    """What a reader may see. 'self': the acting agent's own view. 'public': an outside observer (no hole cards,
    nothing derived from them); use it when the LLM analyses this player as an opponent."""
    if observer == "self":
        return {k: v for k, v in rec.items() if k != "replay"}
    if observer != "public":
        raise ValueError(observer)
    obs = {k: v for k, v in rec["observation"].items() if k != "hole"}
    out = {"schema": rec["schema"], "agent": {"name": rec["agent"]["name"]}, "observation": obs,
           "decision": {k: rec["decision"][k] for k in ("action", "amount_bb")}}
    rv = rec.get("review", {})
    if rv:
        out["review"] = {k: rv[k] for k in ("outcome_bb", "shown", "showdown") if k in rv}
        if rv.get("my_cards_shown"):
            out["observation"]["hole_shown_at_showdown"] = rec["observation"]["hole"]
    return out
