"""Candidate P1 (programme priority 2, user 22 Dec): opponent-conditioned post-flop shove ranges on top of L1.1.

L1.1 gives a player who goes all in post-flop the same range as any post-flop raiser: pre-flop width times a
board "keep" (top share of hands on this board). Against actual holdings that range is too wide: on dev seed 103
its equity is 0.43 vs a true 0.30 (research/p1_allin_ranges.py, experiments/p1_allin_ranges_dev.md).

This candidate changes ONLY the shover's keep when L1.1 faces a post-flop all-in: keep x m, with m from a table
fitted on dev seeds 101-102 per public context cell (street; bet / raise / check-raise; the shover's observed
aggression in L1.1's own public opponent model; shove size vs pot; stage), backing off to coarser cells when thin.
The calling rule (equity vs price plus L1.1's margins) is L1.1's, unchanged: this is a range correction, not a
calling-policy change. Every other decision is L1.1 (`e1b_hu_sc`).

    make("e1b_hu_ar", seed)                      the table poker/agents/data/p1_shover_keep_v0.json
    make("e1b_hu_ar:0.4", seed)                  same, but calls costing under 0.4 of the pot keep L1.1's range
"""
from __future__ import annotations

import json
import os

from .l1_shovecall import ShoveCallAgent

TABLE = os.path.join(os.path.dirname(__file__), "data", "p1_shover_keep_v0.json")


def shover_of(obs):
    """Seat of the player whose post-flop all-in the agent faces, or None."""
    if obs.street < 1 or obs.to_call <= 0:
        return None
    raises = [e for e in obs.street_events() if e.kind == "r"]
    if not raises:
        return None
    v = raises[-1].seat
    if v == obs.seat or obs.stacks[v] != 0 or not obs.active[v]:
        return None
    return v


def shove_features(obs, v, agg_est: float) -> dict:
    """Public context of a post-flop shove (no hidden information)."""
    ev = obs.street_events()
    i_last = max(i for i, e in enumerate(ev) if e.kind == "r")
    before = ev[:i_last]
    prior_raise = any(e.kind == "r" for e in before)
    v_checked = any(e.seat == v and e.kind == "c" and e.to_call == 0 for e in before)
    how = "checkraise" if v_checked else ("raise" if prior_raise else "bet")
    last = ev[i_last]
    size = last.amount / max(1, last.pot_before)
    t = obs.tournament or {}
    left = t.get("left", obs.n_players)
    paid = sum(1 for p in t.get("prizes", [1, 1, 1]) if p > 0)
    return {"street": obs.street, "how": how, "size": "small" if size <= 0.75 else "pot" if size <= 1.5 else "over",
            "stage": "hu" if left == 2 else "late" if left <= paid + 1 else "early",
            "agg": "low" if agg_est < 0.40 else "mid" if agg_est < 0.55 else "high",
            "ip": obs.position() > obs.position(v),
            "pre_aggr": [e.seat for e in obs.history if e.street == 0 and e.kind == "r"][-1:] == [v],
            "multi": sum(obs.active) > 2, "shove_bb": round(last.amount / obs.bb, 2),
            "pot_bb": round(obs.pot / obs.bb, 2)}


def table_multiplier(table: dict, f: dict) -> float:
    for lvl in range(len(table["levels"]) - 1, -1, -1):
        key = "|".join(f"{k}={f[k]}" for k in table["levels"][lvl])
        c = table["cells"].get(key)
        if c:
            return c["m"]
    return 1.0


class AllinRangeAgent(ShoveCallAgent):
    name = "e1b_hu_ar"

    def __init__(self, seed: int = 0, table: str = TABLE, min_size: float = 0.0, **kw):
        super().__init__(seed, **kw)
        self.min_size = min_size  # price guard: when the amount to call is below this share of the pot before it,
        # L1.1's range is kept (cheap calls are where an over-fold is most exploitable)
        with open(table) as fh:
            self.table = json.load(fh)
        self.counts["p1_spots"] = 0

    def _ranges(self, obs):
        widths, keeps = super()._ranges(obs)
        v = shover_of(obs)
        if v is None:
            return widths, keeps
        opp = [s for s in range(obs.n_players) if s != obs.seat and obs.active[s]]
        i = opp.index(v)
        f = shove_features(obs, v, self.model.get(obs.players[v]).est("agg"))
        if obs.to_call / max(1, obs.pot - obs.to_call) < self.min_size:  # the price we are offered, as a pot share
            return widths, keeps
        m = table_multiplier(self.table, f)
        keeps = list(keeps)
        keeps[i] = max(0.02, keeps[i] * m)
        self.counts["p1_spots"] += 1
        self._p1 = {"p1_keep_mult": m, "p1_cell": f}
        return widths, keeps

    def _postflop(self, obs):
        self._p1 = None
        a = super()._postflop(obs)
        if self._p1:
            self.last.update(self._p1)
        return a
