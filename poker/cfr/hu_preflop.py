"""Heads-up short-stack preflop games beyond push/fold, solved with vector-form CFR+.

Staged expansion of the frozen push/fold control (poker/cfr/pushfold.py):
  "pushfold"  button: fold | jam;                      big blind vs jam: fold | call
  "limp"      + button limp; big blind vs limp: check | jam; button vs that jam: fold | call
  "minraise"  + button min-raise to 2 bb; big blind vs raise: fold | call | jam; button vs jam: fold | call
  "reshove"   = "minraise" (the big blind's jam over a raise is the reshove); kept as its own name so the
              stages can be switched on one at a time: "minraise" without the reshove gives the big blind
              only fold | call over a raise.

Hands use the 169 classes with exact card-removal weights. Pots that reach the flop without an all-in are
valued by a declared postflop model, because this is a preflop-only game:
  "checkdown"  both players check to showdown: the button wins pot x equity. Biased in favour of weak
               hands that see flops cheaply; used only to make the tree solvable, never reported as
               full-game value. In play, postflop decisions after such a line go to the frozen reference.
All values are chip EV in big blinds for the button. Exploitability is exact within this game only.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

BTN, BB = 0, 1


@dataclass
class Node:
    player: int | None  # BTN, BB or None for terminal
    actions: list[str] = field(default_factory=list)
    children: dict = field(default_factory=dict)
    kind: str = ""  # terminal kind: fold_btn, fold_bb, allin, flop
    pot: float = 0.0  # total pot at a terminal (flop / allin)
    btn_in: float = 0.0  # button's investment at a terminal
    name: str = ""


def build_tree(stage: str, S: float, ante: float = 0.0) -> Node:
    """Preflop tree for effective stack S big blinds (blinds 0.5 / 1, per-player ante `ante` bb, both included
    in S: a jam puts S in). Investments below exclude the ante, which `term` adds to both players."""
    S = S - ante

    def term(kind, btn_in, bb_in, name):
        return Node(None, kind=kind, pot=btn_in + bb_in + 2 * ante, btn_in=btn_in + ante, name=name)

    def jam_resp(name, btn_in, bb_in, who_jams):
        # the other player faces an all-in for S: fold or call
        if who_jams == BTN:
            return Node(BB, ["fold", "call"], {"fold": term("fold_bb", btn_in, bb_in, name + "f"),
                                               "call": term("allin", S, S, name + "c")}, name=name)
        return Node(BTN, ["fold", "call"], {"fold": term("fold_btn", btn_in, bb_in, name + "f"),
                                            "call": term("allin", S, S, name + "c")}, name=name)

    root = Node(BTN, ["fold", "jam"], name="r")
    root.children["fold"] = term("fold_btn", 0.5, 1.0, "rf")
    root.children["jam"] = jam_resp("rj", S, 1.0, BTN)
    if stage in ("limp", "minraise", "reshove"):
        root.actions.append("limp")
        root.children["limp"] = Node(BB, ["check", "jam"], {
            "check": term("flop", 1.0, 1.0, "rlk"),
            "jam": jam_resp("rlj", 1.0, S, BB)}, name="rl")
    if stage in ("minraise", "reshove") and S > 2:
        acts = ["fold", "call"] + (["jam"] if stage == "reshove" else [])
        ch = {"fold": term("fold_bb", 2.0, 1.0, "rrf"), "call": term("flop", 2.0, 2.0, "rrc")}
        if stage == "reshove":
            ch["jam"] = jam_resp("rrj", 2.0, S, BB)
        root.actions.append("raise2")
        root.children["raise2"] = Node(BB, acts, ch, name="rr")
    return root


class HUPreflop:
    def __init__(self, stage: str, S: float, E: np.ndarray, W: np.ndarray, ante: float = 0.0):
        self.stage, self.S, self.E, self.W, self.ante = stage, S, E, W, ante
        self.root = build_tree(stage, S, ante)
        self.nodes = []
        self._index(self.root)
        self.regret = {n.name: np.zeros((169, len(n.actions))) for n in self.nodes}
        self.ssum = {n.name: np.zeros((169, len(n.actions))) for n in self.nodes}
        self.tot = W.sum()

    def _index(self, n):
        if n.player is not None:
            self.nodes.append(n)
            for c in n.children.values():
                self._index(c)

    def _payoff(self, n) -> np.ndarray:
        """Button payoff matrix U[i, j] (button class i, big blind class j) at a terminal."""
        if n.kind == "fold_btn":
            return np.full((169, 169), -n.btn_in)
        if n.kind == "fold_bb":
            return np.full((169, 169), n.pot - n.btn_in)
        # allin or flop (checkdown): button wins pot x equity
        return n.pot * self.E - n.btn_in

    def _strategy(self, name, avg=False):
        r = self.ssum[name] if avg else np.maximum(self.regret[name], 0)
        z = r.sum(1, keepdims=True)
        k = r.shape[1]
        return np.where(z > 0, r / np.where(z > 0, z, 1), 1.0 / k)

    def _walk(self, n, rb, rbb, t, update, avg=False):
        """Returns (button values per button class, big blind values per big blind class), both unnormalised by
        the other player's reach (counterfactual values)."""
        if n.player is None:
            U = self._payoff(n) * self.W
            return U @ rbb, -(rb @ U)
        sig = self._strategy(n.name, avg)
        vb, vbb = np.zeros(169), np.zeros(169)
        child_b, child_bb = [], []
        for k, a in enumerate(n.actions):
            if n.player == BTN:
                cb, cbb = self._walk(n.children[a], rb * sig[:, k], rbb, t, update, avg)
            else:
                cb, cbb = self._walk(n.children[a], rb, rbb * sig[:, k], t, update, avg)
            child_b.append(cb)
            child_bb.append(cbb)
            vb += cb
            vbb += cbb
        if n.player == BTN:
            # the button's counterfactual values below this node do not depend on its own reach, so each child's
            # button value is already the value of taking that action
            act = np.stack(child_b, 1)
            node_v = (sig * act).sum(1)
            if update:
                self.regret[n.name] = np.maximum(self.regret[n.name] + act - node_v[:, None], 0)
                self.ssum[n.name] += t * rb[:, None] * sig
            return node_v, vbb
        act = np.stack(child_bb, 1)
        node_v = (sig * act).sum(1)
        if update:
            self.regret[n.name] = np.maximum(self.regret[n.name] + act - node_v[:, None], 0)
            self.ssum[n.name] += t * rbb[:, None] * sig
        return vb, node_v

    def solve(self, iters=1000):
        one = np.ones(169)
        curve = []
        for t in range(1, iters + 1):
            self._walk(self.root, one, one, t, True)
            if t in (10, 100) or t == iters:
                curve.append((t, self.exploitability()))
        return curve

    def value(self, avg=True) -> float:
        one = np.ones(169)
        vb, _ = self._walk(self.root, one, one, 0, False, avg)
        return float(vb.sum() / self.tot)

    def _br(self, n, rb, rbb, who):
        """Best-response value for `who` against the other's average strategy (vector over who's classes)."""
        if n.player is None:
            U = self._payoff(n) * self.W
            return U @ rbb if who == BTN else -(rb @ U)
        if n.player == who:
            vals = [self._br(n.children[a], rb, rbb, who) for a in n.actions]
            return np.max(np.stack(vals, 1), 1)
        sig = self._strategy(n.name, True)
        out = np.zeros(169)
        for k, a in enumerate(n.actions):
            if n.player == BTN:
                out += self._br(n.children[a], rb * sig[:, k], rbb, who)
            else:
                out += self._br(n.children[a], rb, rbb * sig[:, k], who)
        return out

    def exploitability(self) -> float:
        one = np.ones(169)
        v = self.value(True)
        brb = float(self._br(self.root, one, one, BTN).sum() / self.tot)
        brbb = float(self._br(self.root, one, one, BB).sum() / self.tot)
        return 0.5 * ((brb - v) + (brbb + v))

    def average(self) -> dict[str, np.ndarray]:
        return {n.name: self._strategy(n.name, True) for n in self.nodes}
