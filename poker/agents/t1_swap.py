"""T1 attribution swaps (thread "Rebuild the poker bot around T1-icm"; diagnostic only, never a candidate).

The inverse of W3 (`w3_swap.py`): SNG-T1-icm (`sngnet:.../sng_t1_icm.npz`, greedy) plays every decision except one
node, where L1.1 (`e1b_hu_sc`) chooses instead. Both sub-agents see every hand start and end. Played through whole
tournaments against the Level 1 fields, the change from plain T1-icm says how much of T1's result there comes from
that node. Nodes:

  pre_all     every pre-flop decision (T1 keeps only its post-flop play)
  hu          every decision once two players are left (heads-up stage)
  pre_firstin pre-flop, nobody else has called or raised (includes the small blind; the big blind's free check too)
  pre_limp    pre-flop, others have only called (limped), no raise
  pre_raise   pre-flop, facing a raise that is not all in
  pre_allin   pre-flop, facing a raise that puts the raiser all in
  pre_short   every pre-flop decision with my stack (behind + bet) <= 15 bb
  pre_deep    every pre-flop decision with my stack > 15 bb
  weakshove   pre-flop, first in (nobody has called or raised), T1 chose all in with a bottom-50% hand
              (preflop_rank < 0.5): L1.1 decides that one decision instead

    make("t1swap:pre_all", seed)
"""
from __future__ import annotations

from .base import Agent
from ..environment.actions import RAISE

NODES = ("pre_all", "hu", "weakshove", "pre_firstin", "pre_limp", "pre_raise", "pre_allin", "pre_short", "pre_deep")
SHORT_BB = 15  # pre_short / pre_deep split: my stack behind + my bet this street, in big blinds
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
        if obs.street == 0 and self.node.startswith("pre_") and self.node != "pre_all" and self._pre_node(obs) == self.node:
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

    @staticmethod
    def _pre_node_of(obs, node):
        if node in ("pre_short", "pre_deep"):
            short = (obs.my_stack + obs.my_bet) <= SHORT_BB * obs.bb
            return "pre_short" if short else "pre_deep"
        ev = [e for e in obs.history if e.street == 0 and e.seat != obs.seat and e.kind in ("c", "r")]
        raises = [e for e in ev if e.kind == "r"]
        if not ev:
            return "pre_firstin"
        if not raises:
            return "pre_limp"
        last = raises[-1]
        # the raiser is all in if nothing is left behind (stacks are chips behind)
        return "pre_allin" if obs.stacks[last.seat] == 0 else "pre_raise"

    def _pre_node(self, obs):
        return self._pre_node_of(obs, self.node)

    def explain(self) -> dict:
        return {"node": self.node, "swapped": self.swapped, "decisions": self.decisions}
