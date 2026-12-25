"""W3 policy-swap oracles (weakness programme, diagnostic only; never a candidate).

L1.1 (`e1b_hu_sc`) plays every decision except one node, where SNG-T1-icm (`sngnet:.../sng_t1_icm.npz`) chooses
instead. Both sub-agents see every hand start and end, so their opponent statistics stay complete. The value of a
swap, played through whole tournaments, is how much of L1.1's result at that node an existing, implementable
policy recovers (a policy oracle that uses only what L1.1 can see). Nodes:

  post_facing   post-flop, a bet or raise to call
  post_free     post-flop, nothing to call (bet or check)
  post_all      every post-flop decision
  pre_all       every pre-flop decision

    make("w3swap:post_facing", seed)
"""
from __future__ import annotations

from .base import Agent

NODES = ("post_facing", "post_free", "post_all", "pre_all")
T1_PATH = "training/checkpoints/sng_t1_icm.npz"


class SwapAgent(Agent):
    name = "w3swap"

    def __init__(self, seed: int = 0, node: str = "post_facing"):
        super().__init__(seed)
        assert node in NODES, node
        from poker.agents.l1_shovecall import ShoveCallAgent
        from poker.agents.neural import load
        from poker.agents.sng_neural import SNGNeuralAgent
        self.node = node
        self.base = ShoveCallAgent(seed)
        self.alt = SNGNeuralAgent(seed + 7, load(T1_PATH), greedy=True)
        self.swapped = 0
        self.decisions = 0

    def new_hand(self, seat, n):
        super().new_hand(seat, n)
        self.base.new_hand(seat, n)
        self.alt.new_hand(seat, n)

    def end_hand(self, result):
        self.base.end_hand(result)
        self.alt.end_hand(result)

    def use_alt(self, obs) -> bool:
        if self.node == "pre_all":
            return obs.street == 0
        if obs.street == 0:
            return False
        if self.node == "post_all":
            return True
        return (obs.to_call > 0) == (self.node == "post_facing")

    def act(self, obs):
        self.decisions += 1
        if self.use_alt(obs):
            self.swapped += 1
            return self.alt.act(obs)
        return self.base.act(obs)

    def explain(self) -> dict:
        return {"node": self.node, "swapped": self.swapped, "decisions": self.decisions}
