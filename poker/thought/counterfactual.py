"""Decision counterfactuals: re-run the same decision with one belief changed.

Two kinds, never mixed:
  decision counterfactual  what would the POLICY have chosen with different estimates? Exact: the same decision
                           code runs on the recorded state with the same random draw.
  outcome counterfactual   what would have HAPPENED? Exact only for folding (recorder: review.counterfactual_fold_bb);
                           anything else depends on how opponents would have responded and is refused here.
"""
from __future__ import annotations

import random

import numpy as np

from .record import _r, action_label, bb, obs_from_raw

E1A_ESTIMATES = {
    "eq": "equity vs estimated ranges",
    "req": "required equity (price)",
    "fold_est": "post-flop fold estimate used for bluffs and thin value",
    "villain_fold_to_3bet": "preflop raiser's fold-to-3-bet estimate",
    "widths": "opponent preflop range widths (re-estimates equity)",
    "keeps": "opponent post-flop narrowing (re-estimates equity)",
}
NOT_MODELLED = {
    "bluff_probability": "E1-A has no estimate of how often an opponent bluffs; the nearest quantities are "
                         "the opponent's aggression (agg -> keeps) and range width",
}


class Unsupported(ValueError):
    pass


def _e1a_agent(rec):
    from ..agents.mathematical import MathematicalAgent
    a = rec["agent"]
    return MathematicalAgent(0, samples=a["samples"], adapt=a["adapt"], params=a["params"])


def _run_e1a(agent, obs, est, draw_value):
    used = []

    def draw():
        if draw_value is None:
            used.append(True)
            return 0.0  # placeholder; result reported as stochastic below
        return draw_value
    a = agent._decide(obs, est, draw)
    out = {"action": action_label(obs, a), "amount_bb": bb(a.amount, obs) if a.kind == "r" else None,
           "reason": agent.last.get("why"), "rules_tested": agent.last.get("rules")}
    if used:
        p = next((r.get("probability") for r in agent.last["rules"] if "probability" in r), None)
        alt = agent._decide(obs, est, lambda: 0.999999)
        out = {"stochastic": True, "probability_of_first": _r(p, 3),
               "if_draw_low": out, "if_draw_high": {"action": action_label(obs, alt),
                                                    "reason": agent.last.get("why")},
               "note": "the original decision made no random draw at this point, so both branches are shown"}
    return out


def e1a(rec: dict, mc_samples: int = 3000, **overrides) -> dict:
    """Re-run an E1-A decision with overrides, e.g. e1a(rec, fold_est=0.3) or e1a(rec, widths=[0.1])."""
    for k in overrides:
        if k in NOT_MODELLED:
            raise Unsupported(NOT_MODELLED[k])
        if k not in E1A_ESTIMATES:
            raise Unsupported(f"{k}: not an E1-A estimate; choose from {sorted(E1A_ESTIMATES)}")
    obs = obs_from_raw(rec["replay"]["obs"])
    est = dict(rec["replay"]["est"])
    draw = rec["decision"]["random_draw"]
    agent = _e1a_agent(rec)
    result = {"kind": "decision counterfactual", "changed": overrides,
              "original": {"action": rec["decision"]["action"], "reason": rec["decision"]["reason"]}}
    missing = [k for k in overrides if k not in est]
    if missing:
        raise Unsupported(f"{missing}: this decision did not use that estimate (street {rec['observation']['street']})")
    if "widths" in overrides or "keeps" in overrides:
        # Re-estimate equity for both the recorded and the changed range with the same random numbers, so the
        # difference is the range change, not Monte Carlo noise.
        from ..strategy.ranges import equity_vs_ranges
        keeps0 = est.get("keeps")
        eq_same = equity_vs_ranges(obs.hole, obs.board, est["widths"], mc_samples, random.Random(7), keeps0)
        new_w = overrides.get("widths", est["widths"])
        new_k = overrides.get("keeps", keeps0)
        eq_new = equity_vs_ranges(obs.hole, obs.board, new_w, mc_samples, random.Random(7), new_k)
        result["equity"] = {"recorded": _r(est["eq"], 3), "recorded_range_reestimated": _r(eq_same, 3),
                            "changed_range": _r(eq_new, 3), "samples": mc_samples}
        result["control"] = _run_e1a(agent, obs, {**est, "eq": eq_same}, draw)
        est = {**est, **overrides, "eq": eq_new}
    else:
        est = {**est, **overrides}
    result["counterfactual"] = _run_e1a(agent, obs, est, draw)
    return result


def neural(rec: dict, weights: dict, **features) -> dict:
    """Re-run a PPO/neural decision with named input features changed, e.g. neural(rec, w, aggr_fold_to_bet=0.7)."""
    from ..agents.neural import ACTIONS, forward, legal_mask
    from ..representation.features import NAMES
    obs = obs_from_raw(rec["replay"]["obs"])
    x = np.asarray(rec["replay"]["features"], dtype=np.float32)
    for k, v in features.items():
        if k not in NAMES:
            raise Unsupported(f"{k}: not an input of the network")
        x[NAMES.index(k)] = v
    mask = legal_mask(obs)
    logits, val = forward(weights, x[None])
    logits = np.where(mask, logits[0], -1e9)
    p = np.exp(logits - logits.max())
    p /= p.sum()
    return {"kind": "decision counterfactual", "changed": features,
            "original": {"action": rec["decision"]["action"],
                         "action_probabilities": rec["evaluation"]["action_probabilities"]},
            "counterfactual": {"policy_action": ACTIONS[int(p.argmax())],
                               "action_probabilities": {ACTIONS[k]: _r(p[k], 3) for k in range(len(p)) if mask[k]},
                               "value_estimate_bb": _r(float(val[0]), 2)}}


def outcome(rec: dict, action: str) -> dict:
    if action == "fold":
        v = rec.get("review", {}).get("counterfactual_fold_bb")
        if v is None:
            raise Unsupported("no fold counterfactual for this decision (already a fold, or chips unknown)")
        return {"kind": "outcome counterfactual", "action": "fold", "result_bb": v, "exact": True}
    raise Unsupported("outcome of a non-fold alternative depends on how opponents would have responded; "
                      "it is not a known fact and is not computed")
