"""Behavioural Archetypes and Conditional Deviations (M3/M5 formal extension; user, 21 Dec 22:16).

A Human Behaviour Layer above a theoretically grounded decision engine:

  1. personality and current state   trait strengths (independent parameters) + state (tilt, fear, confidence)
  2. conditional deviation rules     each trait has an explicit trigger on cards, board, history or situation
  3. decision engine                 the E1-A engine with a style genome (ranges, equity, pot odds, position)

The engine decides first; a trait may then replace that decision when its trigger holds, with probability equal
to the trait's strength. Deviations are not the same as mistakes: some are often good (a big fold with one pair
facing a pot-size raise, slow-playing a monster against an aggressive table). Personalities are coherent
(fixed trait mix) while single decisions stay inconsistent (probabilistic triggers).

Ground truth (scoring only, never shown to the agent under test):
  `traits`  the profile's trait strengths and parameters (machine-readable)
  `fired`   (hand number, trait, street) every time a trait actually changed the engine's action
  `state_log` (hand number, state) whenever tilt / fear / confidence switches on or off
  `switch_log` (hand number, new profile) for a mid-session personality change

Traits
  ace_attachment   pre-flop, facing a raise with any ace the engine would fold -> call
  fit_or_fold      flop, facing a bet, no pair or better (even with a draw), engine continues -> fold
  concealment      post-flop, two pair or better, engine bets with no bet to call -> check
  sunk_cost        facing a bet after putting >= 25% of the starting stack in this hand, engine folds -> call
  chase            facing a bet with a flush or open-ended straight draw, engine folds -> call
  good_fold        facing a bet >= 0.9 pot with exactly one pair, engine calls -> fold
  tilt             after losing >= trigger bb in a hand, for `hands` hands: engine check/call -> raise when the
                   hand is in its top 60% (wider, more aggressive)
  fear             after losing >= trigger bb in a hand, for `hands` hands: engine call/raise -> fold unless
                   two pair or better post-flop or top 15% pre-flop (excessive caution)
  overconfidence   after winning >= trigger bb in a hand, for `hands` hands: engine fold -> call (marginal
                   calls) and engine check -> bet half pot (bluffs), each at strength
  inconsistency    any decision: a random legal action at this rate

    make("arch:ace_believer", seed)
    make("arch:ace_believer,shift=tilter@40", seed)     personality change at the player's 40th hand
"""
from __future__ import annotations

from ..environment.actions import CALL, FOLD, RAISE, Action
from ..strategy import bet_sizing as bs
from .adversarial_pop import _Moded, _random_legal
from .genome import STARTING_STYLES, to_params
from .scenario_pop import pct
from ..reads.regime import made_class

DEFAULT_STATE = {"trigger_bb": 25, "hands": 25}

PROFILES = {
    # name: (base style, {trait: strength}, {state trait: params})
    "ace_believer": ("tight", {"ace_attachment": 0.8, "fit_or_fold": 0.7}, {}),
    "wild_slowplayer": ("aggressive", {"concealment": 0.5, "inconsistency": 0.08}, {}),
    "frightened_tight": ("tight", {"fear": 0.7}, {"fear": {"trigger_bb": 30, "hands": 25}}),
    "impulsive_gambler": ("bluffer", {"sunk_cost": 0.7, "chase": 0.7, "good_fold": 0.25}, {}),
    "tilter": ("tight", {"tilt": 0.6}, {"tilt": {"trigger_bb": 25, "hands": 30}}),
    "overconfident": ("adaptive", {"overconfidence": 0.5}, {"overconfidence": {"trigger_bb": 20, "hands": 20}}),
    "sticky_with_big_folds": ("positional", {"sunk_cost": 0.5, "good_fold": 0.4}, {}),
    "fit_or_fold_nit": ("tight", {"fit_or_fold": 0.9}, {}),
    "trapper": ("tight", {"concealment": 0.7}, {}),
    "mixed_human": ("adaptive", {"ace_attachment": 0.3, "sunk_cost": 0.3, "tilt": 0.3, "concealment": 0.2,
                                 "inconsistency": 0.04}, {"tilt": {"trigger_bb": 30, "hands": 20}}),
}
TRAITS = ("ace_attachment", "fit_or_fold", "concealment", "sunk_cost", "chase", "good_fold", "tilt", "fear",
          "overconfidence", "inconsistency")


def has_draw(hole, board) -> bool:
    cards = list(hole) + list(board)
    suits = [c[1] for c in cards]
    for s in "shdc":
        if suits.count(s) == 4 and any(c[1] == s for c in hole):
            return True
    order = "A23456789TJQKA"
    ranks = {order.index(c[0]) for c in cards if c[0] != "A"} | ({0, 13} if any(c[0] == "A" for c in cards) else set())
    for lo in range(0, 10):
        if all(r in ranks for r in range(lo, lo + 4)) and lo > 0 and lo + 4 <= 13:
            return True
    return False


class Archetype(_Moded):
    name = "archetype"

    def __init__(self, seed: int = 0, profile: str = "ace_believer", shift: tuple[str, int] | None = None):
        super().__init__(seed, STARTING_STYLES["tight"])
        self.hand_no = 0
        self.fired: list[tuple[int, str, int]] = []
        self.state_log: list[tuple[int, str]] = []
        self.switch_log: list[tuple[int, str]] = []
        self.shift = shift
        self.state = {"tilt": 0, "fear": 0, "overconfidence": 0}
        self.start_stack = None
        self._load(profile)

    def _load(self, profile: str) -> None:
        base, strengths, params = PROFILES[profile]
        self.profile = profile
        self.mode = profile
        self.genome = dict(STARTING_STYLES[base])
        self.p = {**self.DEFAULTS, **to_params(self.genome)}
        self.strength = {t: strengths.get(t, 0.0) for t in TRAITS}
        self.params = {t: {**DEFAULT_STATE, **params.get(t, {})} for t in ("tilt", "fear", "overconfidence")}
        self.traits = {"profile": profile, "base_style": base, "strength": dict(self.strength),
                       "state_params": {t: self.params[t] for t in self.params if self.strength[t] > 0}}

    # ------------------------------------------------------------------ state
    def end_hand(self, res):
        super().end_hand(res)
        self.hand_no += 1
        won = res.payoffs[self.seat] / max(1, res.bb)
        for t in ("tilt", "fear", "overconfidence"):
            if self.state[t] > 0:
                self.state[t] -= 1
                if self.state[t] == 0:
                    self.state_log.append((self.hand_no, f"{t} off"))
            if self.strength[t] <= 0:
                continue
            trig = self.params[t]["trigger_bb"]
            hit = (won <= -trig) if t in ("tilt", "fear") else (won >= trig)
            if hit:
                if self.state[t] == 0:
                    self.state_log.append((self.hand_no, f"{t} on"))
                self.state[t] = self.params[t]["hands"]
        if self.shift and self.hand_no == self.shift[1]:
            self._load(self.shift[0])
            self.switch_log.append((self.hand_no, self.shift[0]))

    # ------------------------------------------------------------------ decisions
    def _fire(self, trait: str, obs) -> bool:
        s = self.strength[trait]
        if s > 0 and self.rng.random() < s:
            self.fired.append((self.hand_no, trait, obs.street))
            return True
        return False

    def act(self, obs):
        if self.start_stack is None or obs.street == 0 and not any(e.seat == obs.seat for e in obs.history):
            self.start_stack = obs.my_stack + obs.my_bet + (obs.blinds[obs.seat] if obs.blinds else 0)
        a = super().act(obs)
        if self.strength["inconsistency"] > 0 and self.rng.random() < self.strength["inconsistency"]:
            self.fired.append((self.hand_no, "inconsistency", obs.street))
            return _random_legal(obs, self.rng)
        facing = obs.to_call > 0
        p = pct(obs.hole)
        if obs.street == 0:
            if facing and a.kind == FOLD and "A" in (obs.hole[0][0], obs.hole[1][0]) \
                    and any(e.kind == "r" for e in obs.street_events()) and self._fire("ace_attachment", obs):
                return Action(CALL)
            return self._state_rules(obs, a, p, None)
        cls = made_class(obs.hole, obs.board)
        draw = has_draw(obs.hole, obs.board)
        pot_before = obs.pot - obs.to_call
        if facing:
            invested = (self.start_stack or 1) - obs.my_stack - obs.my_bet
            if obs.street == 1 and cls == "weak" and a.kind != FOLD and self._fire("fit_or_fold", obs):
                return Action(FOLD)
            if a.kind == FOLD and draw and self._fire("chase", obs):
                return Action(CALL)
            if a.kind == FOLD and invested >= 0.25 * (self.start_stack or 1) and self._fire("sunk_cost", obs):
                return Action(CALL)
            if a.kind == CALL and cls == "medium" and obs.to_call >= 0.9 * pot_before and obs.can_fold \
                    and self._fire("good_fold", obs):
                return Action(FOLD)
        elif a.kind == RAISE and cls == "strong" and self._fire("concealment", obs):
            return Action(CALL)
        return self._state_rules(obs, a, p, cls)

    def _state_rules(self, obs, a, p, cls):
        if self.state["tilt"] and a.kind in (CALL,) and p >= 0.4 and obs.can_raise and self._fire("tilt", obs):
            return bs.bet(obs, 0.75) if obs.street else bs.three_bet(obs, 3.0)
        if self.state["fear"] and a.kind in (CALL, RAISE) and obs.to_call > 0 and obs.can_fold:
            strong = (cls == "strong") if cls else p >= 0.85
            if not strong and self._fire("fear", obs):
                return Action(FOLD)
        if self.state["overconfidence"]:
            if a.kind == FOLD and obs.to_call > 0 and self._fire("overconfidence", obs):
                return Action(CALL)
            if a.kind == CALL and obs.to_call == 0 and obs.street > 0 and obs.can_raise and self._fire("overconfidence", obs):
                return bs.bet(obs, 0.5)
        return a


def make_arch(spec: str, seed: int):
    profile, *opts = spec.split(",")
    shift = None
    if "off" in opts:  # fixed twin: same base style, every trait off (the "style is not a trait" control)
        a = Archetype(seed, profile)
        a.strength = {t: 0.0 for t in TRAITS}
        a.traits["strength"] = dict(a.strength)
        a.traits["twin_of"] = profile
        return a
    for o in opts:
        if o.startswith("shift="):
            other, at = o[6:].split("@")
            shift = (other, int(at))
    return Archetype(seed, profile, shift)
