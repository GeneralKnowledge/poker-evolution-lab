"""T1 attribution swaps (thread "Rebuild the poker bot around T1-icm"; diagnostic only, never a candidate).

The inverse of W3 (`w3_swap.py`): SNG-T1-icm (`sngnet:.../sng_t1_icm.npz`, greedy) plays every decision except one
node, where L1.1 (`e1b_hu_sc`) chooses instead. Both sub-agents see every hand start and end. Played through whole
tournaments against the Level 1 fields, the change from plain T1-icm says how much of T1's result there comes from
that node. Nodes:

  pre_all     every pre-flop decision (T1 keeps only its post-flop play)
  hu          every decision once two players are left (heads-up stage)
  weakshove   pre-flop, first in (nobody has called or raised), T1 chose all in with a bottom-50% hand
              (preflop_rank < 0.5): L1.1 decides that one decision instead

    make("t1swap:pre_all", seed)
"""
from __future__ import annotations

from .base import Agent
from ..environment.actions import RAISE

NODES = ("pre_all", "hu", "weakshove")
T1_PATH = "training/checkpoints/sng_t1_icm.npz"


class T1SwapAgent(Agent):
    name = "t1swap"

    def __init__(self, seed: int = 0, node: str = "pre_all"):
        super().__init__(seed)
        assert node in NODES, node
        from poker.agents.l1_shovecall import ShoveCallAgent
        from poker.agents.neural import load
        from poker.agents.sng_neural import SNGNeuralAgent
        self.node = node
        self.base = SNGNeuralAgent(seed + 7, load(T1_PATH), greedy=True)
        self.alt = ShoveCallAgent(seed)
        self.swapped = 0
        self.decisions = 0

    def new_hand(self, seat, n):
        super().new_hand(seat, n)
        self.base.new_hand(seat, n)
        self.alt.new_hand(seat, n)

    def end_hand(self, result):
        self.base.end_hand(result)
        self.alt.end_hand(result)

    def act(self, obs):
        self.decisions += 1
        if self.node == "pre_all" and obs.street == 0:
            self.swapped += 1
            return self.alt.act(obs)
        if self.node == "hu" and obs.tournament and obs.tournament["left"] == 2:
            self.swapped += 1
            return self.alt.act(obs)
        a = self.base.act(obs)
        if self.node == "weakshove" and obs.street == 0 and a.kind == RAISE and obs.can_raise \
                and a.amount >= obs.max_raise_to \
                and not any(e.street == 0 and e.kind in ("c", "r") and e.seat != obs.seat for e in obs.history):
            from ..strategy.equity import preflop_rank
            if preflop_rank(obs.hole) < 0.5:
                self.swapped += 1
                return self.alt.act(obs)
        return a

    def explain(self) -> dict:
        return {"node": self.node, "swapped": self.swapped, "decisions": self.decisions}
