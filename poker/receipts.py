"""Decision receipts (milestone M0 "auditable", user decision 21 Dec 19:27; audit finding F5).

`ReceiptAgent` wraps any agent and writes one receipt per decision. It is logging only: it reads the
observation and the wrapped agent's state but never draws from its random generator or changes what it
sees, so the wrapped agent's decisions and the tournament history are identical with or without receipts
(checked by `research/receipts_check.py`).

A receipt holds, in order of the agent's decisions:
  seq          decision number within the tournament for this agent
  situation    the verified situation summary (poker/situation.py; error kind if it could not be built)
  legal        what the agent was allowed to do (to_call, can_fold, min/max raise-to)
  action       what it did (kind, amount)
  why          the wrapped agent's own explanation (`explain()`: reason, equity, required equity, ranges, ...)
  rng_before   fingerprint of the agent's random state before deciding (sha256, 16 hex): with the history,
               it pins down any randomised choice for later replay (gate probe P4)
  obs_digest   fingerprint of the observation the agent saw (sha256, 16 hex)

    make("receipt:e1b_hu", seed)  ->  ReceiptAgent(make("e1b_hu", seed))
"""
from __future__ import annotations

import hashlib
import json

from .environment.actions import Action
from .environment.observations import Obs
from .situation import SituationError, build

SUMMARY = ("position", "street", "stage", "band", "band_smallest", "own_band", "eff_largest_bb", "eff_smallest_bb",
           "spr", "n_in_hand", "multiway", "to_act_after", "pot_odds", "facing_allin", "to_call", "pot")


def _h(x) -> str:
    return hashlib.sha256(repr(x).encode()).hexdigest()[:16]


def _plain(v):
    if isinstance(v, float):
        return round(v, 4)
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (int, str, bool)) or v is None:
        return v
    return repr(v)


class ReceiptAgent:
    """Transparent wrapper: every attribute not defined here is the wrapped agent's."""

    def __init__(self, inner):
        self.__dict__["inner"] = inner
        self.__dict__["receipts"] = []

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def __setattr__(self, k, v):
        setattr(self.inner, k, v)

    @property
    def name(self):
        return f"receipt:{self.inner.name}"

    def new_hand(self, seat: int, n_players: int) -> None:
        self.inner.new_hand(seat, n_players)

    def end_hand(self, result) -> None:
        self.inner.end_hand(result)

    def explain(self) -> dict:
        return self.inner.explain()

    def act(self, obs: Obs) -> Action:
        rng = getattr(self.inner, "rng", None)
        rng_before = _h(rng.getstate()) if rng is not None else None
        try:
            sit = build(obs)
            situation = {k: _plain(getattr(sit, k)) for k in SUMMARY}
        except SituationError as e:
            situation = {"error": e.kind, "detail": e.detail}
        a = self.inner.act(obs)
        legal = {"to_call": obs.to_call, "can_fold": getattr(obs, "can_fold", None),
                 "min_raise_to": getattr(obs, "min_raise_to", None), "max_raise_to": getattr(obs, "max_raise_to", None)}
        why = _plain(self.inner.explain())
        if isinstance(why, dict):
            why.pop("situation", None)  # already recorded above
        self.receipts.append({"seq": len(self.receipts), "situation": situation, "legal": _plain(legal),
                              "action": {"kind": a.kind, "amount": getattr(a, "amount", None)},
                              "why": why, "rng_before": rng_before, "obs_digest": _h(obs)})
        return a

    def dump(self) -> str:
        return "\n".join(json.dumps(r, sort_keys=True, separators=(",", ":")) for r in self.receipts)
