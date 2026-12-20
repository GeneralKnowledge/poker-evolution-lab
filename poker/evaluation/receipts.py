"""Decision receipts: a compact record of what an agent believed when it acted.

Built only from the agent's own state after `act` (its reported reasoning, its own features and its own action
probabilities). No other player's cards are read. Each estimate is labelled by kind so that a belief (an estimate
the agent acts on) is never confused with a reference feature it merely sees.
"""
from __future__ import annotations

import numpy as np

from ..environment.observations import Obs
from ..strategy.pot_odds import required_equity


def _neural(agent, obs: Obs) -> dict:
    from ..agents.neural import forward, legal_mask
    from ..representation.features import NAMES
    x = agent.last_x
    mask = legal_mask(obs)
    logits, v = forward(agent.w, x[None])
    logits = np.where(mask, logits[0], -1e9)
    p = np.exp(logits - logits.max())
    p /= p.sum()
    return {"kind": "neural", "policy": [round(float(q), 4) for q in p], "legal": [bool(m) for m in mask],
            "confidence": round(float(p.max()), 4), "value_bb": round(float(v[0]), 3),
            "equity_random": round(float(x[NAMES.index("equity_random")]), 4),
            "equity_kind": "reference (vs random hands, not a range belief)"}


def _math(last: dict) -> dict:
    r = {"kind": "mathematical", "equity_kind": "belief (vs estimated opponent ranges)"}
    for k in ("eq", "req", "widths", "why", "spr", "rank", "raises"):
        if k in last:
            r[k] = last[k]
    return r


def receipt(agent, obs: Obs) -> dict:
    """Call right after agent.act(obs)."""
    out = {"price": round(required_equity(obs.to_call, obs.pot), 4), "street": obs.street,
           "to_call": obs.to_call, "pot": obs.pot}
    inner = getattr(agent, "inner", agent)
    name = type(inner).__name__
    if name == "NeuralAgent":
        out.update(_neural(inner, obs))
    elif name == "MathematicalAgent":
        out.update(_math(getattr(inner, "last", {}) or {}))
    elif name == "FallbackAgent":
        last = getattr(inner, "last", {}) or {}
        out.update({"kind": "router", "choice": last.get("choice"), "differ": last.get("differ"),
                    "fallback": _math(getattr(inner.ex, "last", {}) or {})})
    else:
        out["kind"] = name
    return out
