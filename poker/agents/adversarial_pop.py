"""Adversarial population for M5 "Copes with change" (user decision 21 Dec 19:05), basic versions.

Six opponents that are hard for a fixed read: they make mistakes, change, or deceive. They are held out of
every training and tuning set; they are evaluation opponents only. Each truthfully reports its current mode in
`mode` (scoring only; never shown to the agent under test).

  mistake     a competent player (adaptive style) that plays a random legal action 8% of the time
  tilt        tight, but after losing more than 25 bb in one hand plays loose-aggressive for the next 30 hands
  switcher    alternates tight and aggressive without warning, every 40 to 80 hands
  sizer       deceptive sizer: bets big with bluffs and small with value (the reverse of a size tell)
  randomiser  ignores its cards: fixed action frequencies and random sizes
  adapter     adapts to the table: bluffs more when the players it faces fold too much, less when they call
  drifter     gradual change: aggression drifts from tight to aggressive over 120 hands (no single switch point)
  feeder      deliberately misleading evidence: value-only for its first 40 hands (so it looks honest), then
              bluffs heavily with the same sizes

Each type also exists as a fixed opponent (`adv:<kind>,fixed`): the same player with its change switched off
(tilt never tilts, switcher stays tight, adapter never adapts, drifter stays tight, feeder stays honest), so a
result can be split into "beats the style" and "copes with the change".
"""
from __future__ import annotations

from ..environment.actions import CALL, FOLD, RAISE, Action
from ..strategy import bet_sizing as bs
from .base import Agent
from .genome import STARTING_STYLES, GenomeAgent, to_params


class _Moded(GenomeAgent):
    def set_style(self, style: str, **over) -> None:
        self.mode = style
        self.genome = {**STARTING_STYLES[style], **over}
        self.p = {**self.DEFAULTS, **to_params(self.genome)}


class Drifter(_Moded):
    name = "adv_drifter"

    def __init__(self, seed=0, hands=120):
        super().__init__(seed, STARTING_STYLES["tight"])
        self.mode, self.hands, self.hand_no = "tight", hands, 0
        self.switch_log: list[tuple[int, str]] = [(0, "drift start")]
        self.fixed = False

    def end_hand(self, res):
        super().end_hand(res)
        self.hand_no += 1
        if self.fixed:
            return
        x = min(1.0, self.hand_no / self.hands)
        t, a = STARTING_STYLES["tight"], STARTING_STYLES["aggressive"]
        self.genome = {k: t[k] + x * (a[k] - t[k]) for k in t}
        self.p = {**self.DEFAULTS, **to_params(self.genome)}
        self.mode = f"drift {x:.2f}"


class Feeder(_Moded):
    name = "adv_feeder"

    def __init__(self, seed=0, honest_hands=40):
        super().__init__(seed, {**STARTING_STYLES["tight"], "bluff": 0.0})
        self.mode, self.honest, self.hand_no = "honest", honest_hands, 0
        self.switch_log: list[tuple[int, str]] = []
        self.fixed = False

    def end_hand(self, res):
        super().end_hand(res)
        self.hand_no += 1
        if not self.fixed and self.hand_no == self.honest:
            self.set_style("bluffer", bluff=0.4)
            self.mode = "bluffing"
            self.switch_log.append((self.hand_no, "bluffing"))


class Mistake(_Moded):
    name = "adv_mistake"

    def __init__(self, seed=0, rate=0.08):
        super().__init__(seed, STARTING_STYLES["adaptive"])
        self.mode, self.rate = "adaptive", rate

    def act(self, obs):
        a = super().act(obs)
        if self.rng.random() < self.rate:
            self.mode = "mistake"
            return _random_legal(obs, self.rng)
        self.mode = "adaptive"
        return a


class Tilt(_Moded):
    name = "adv_tilt"

    def __init__(self, seed=0, trigger_bb=25, hands=30):
        super().__init__(seed, STARTING_STYLES["tight"])
        self.mode, self.trigger, self.hands, self.left = "tight", trigger_bb, hands, 0
        self.hand_no = 0
        self.switch_log: list[tuple[int, str]] = []

    def end_hand(self, res):
        super().end_hand(res)
        self.hand_no += 1
        if self.left > 0:
            self.left -= 1
            if self.left == 0:
                self.set_style("tight")
        if res.payoffs[self.seat] <= -self.trigger * res.bb:
            if self.left == 0:
                self.switch_log.append((self.hand_no, "tilt"))
            self.left = self.hands
            self.set_style("aggressive")
            self.mode = "tilt"


class Switcher(_Moded):
    name = "adv_switcher"

    def __init__(self, seed=0):
        super().__init__(seed, STARTING_STYLES["tight"])
        self.mode = "tight"
        self.next = self.rng.randint(40, 80)
        self.hand_no = 0
        self.switch_log: list[tuple[int, str]] = []  # (hand number, new mode): truth for scoring only

    def end_hand(self, res):
        super().end_hand(res)
        self.hand_no += 1
        self.next -= 1
        if self.next <= 0:
            self.set_style("aggressive" if self.mode == "tight" else "tight")
            self.switch_log.append((self.hand_no, self.mode))
            self.next = self.rng.randint(40, 80)


class Sizer(_Moded):
    name = "adv_sizer"

    def __init__(self, seed=0):
        super().__init__(seed, STARTING_STYLES["aggressive"])
        self.mode = "sizer"

    def act(self, obs):
        a = super().act(obs)
        if obs.street > 0 and obs.to_call == 0 and a.kind == RAISE and a.amount < obs.max_raise_to:
            why = self.last.get("why", "")
            a = bs.bet(obs, 1.0 if "bluff" in why else 0.33)
        return a


class Randomiser(Agent):
    name = "adv_randomiser"

    def __init__(self, seed=0):
        super().__init__(seed)
        self.mode = "random"

    def act(self, obs):
        return _random_legal(obs, self.rng)


class Adapter(_Moded):
    name = "adv_adapter"

    def __init__(self, seed=0):
        super().__init__(seed, STARTING_STYLES["adaptive"])
        self.mode = "adaptive"

    def end_hand(self, res):
        super().end_hand(res)
        others = [n for i, n in enumerate(res.players) if i != self.seat]
        ftb = sum(self.model.get(n).est("fold_to_bet") for n in others) / max(1, len(others))
        bluff = min(0.4, max(0.0, 0.15 + (ftb - 0.45) * 1.5))
        call = max(-0.08, min(0.08, -0.02 + (0.45 - ftb) * 0.2))
        self.set_style("adaptive", bluff=bluff, call=call)
        self.mode = "exploit-folders" if ftb > 0.5 else "value-vs-callers" if ftb < 0.4 else "adaptive"


def _random_legal(obs, rng) -> Action:
    if obs.to_call == 0:
        if obs.can_raise and rng.random() < 0.4:
            return bs.bet(obs, rng.choice([0.33, 0.5, 0.75, 1.0])) if obs.street else bs.open_raise(obs, 2.5)
        return Action(CALL)
    x = rng.random()
    if x < 0.3 and obs.can_fold:
        return Action(FOLD)
    if x < 0.75 or not obs.can_raise:
        return Action(CALL)
    return bs.bet(obs, rng.choice([0.5, 1.0]))


POP = {"mistake": Mistake, "tilt": Tilt, "switcher": Switcher, "sizer": Sizer, "randomiser": Randomiser,
       "adapter": Adapter, "drifter": Drifter, "feeder": Feeder}


def make_adv(spec: str, seed: int):
    kind, _, opt = spec.partition(",")
    a = POP[kind](seed)
    if opt == "fixed":
        a.fixed = True
        if kind == "tilt":
            a.trigger = 10**9
        elif kind == "switcher":
            a.next = 10**9
        elif kind == "adapter":
            a.end_hand = lambda res, _a=a: GenomeAgent.end_hand(_a, res)
        elif kind == "mistake":
            a.rate = 0.0
    return a
