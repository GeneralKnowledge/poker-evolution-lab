"""Named behaviour scenarios for M3/M4/M5 (user, 21 Dec 20:54: "behavioural regime detection and sizing
interpretation"). Evaluation opponents only: never used for training or tuning.

Each scenario records its true behavioural regime for every hand it plays in `truth` (list of
(hand number, regime)), and the hands where the regime changed in `switch_log`. Truth is for scoring only and
never reaches the agent under test. Regimes use one vocabulary, shared with poker.reads.regime:

  normal        selective, ordinary sizes
  premium       oversized pre-flop aggression concentrated on premium hands (AA, KK, QQ, AK)
  wide          uncontrolled aggression: shoves / big raises with marginal hands (tilt, desperation, lunatic)

and two situation labels that are NOT regimes, because the behaviour is sensible or stylistic, not a change:
  short_shove   jams a wide range at <= 4.5 bb (often correct with antes and position; not a tell of tilt)
  (sizing)      how bet size relates to hand strength is a separate read (poker.reads.regime.SizingRead)

  spec                          behaviour                                                    change
  scn:premium_jammer[,gradual]  normal, then from hand 15-35 jams AA/KK/QQ/AK pre-flop       abrupt / ramps over 30 hands
  scn:short_shover              normal; at <= 4.5 bb jams any pair, any ace, top half        none (situational)
  scn:tilt_spiral               normal; each lost pot >= 10 bb raises a tilt level (0-4),    gradual escalation
                                each level jams a wider range; a level decays after 40 calm hands
  scn:desperate                 jam range widens as its stack falls below its starting stack gradual, stack-driven
  scn:overbettor                lunatic: 1.5-2x pot bets with any hand (incl. king-high)     none (style)
  scn:mixer                     deceptive sizer: every first post-flop bet is 1.25x pot,     none (style)
                                value and bluffs alike
  scn:switcher3[,gradual]       tight -> aggressive -> tight, 20-40 hands each               abrupt / drifts over 12 hands
  scn:conservative              big pre-flop commitments (4.5 bb opens, 4x 3-bets) then      none (style)
                                passive after the flop: never bets or raises, folds to big bets
  scn:targeter                  adapts to each opponent separately: bluffs into players who  continuous
                                fold too often to it, value-bets players who call

Every changing scenario also has a fixed twin `,fixed` (never changes), so a result splits into
"beats the style" and "copes with the change".
"""
from __future__ import annotations

import functools

from ..environment.actions import CALL, FOLD, RAISE, Action
from ..strategy import bet_sizing as bs
from ..strategy.cards import hand_class
from ..strategy.equity import preflop_percentile_table
from .adversarial_pop import _Moded
from .genome import STARTING_STYLES, to_params

PREMIUM = {"AA", "KK", "QQ", "AKs", "AKo"}


@functools.lru_cache(maxsize=1)
def _pct():
    return preflop_percentile_table()


def pct(hole) -> float:
    """Starting-hand percentile, 1 = strongest."""
    return _pct()[hand_class(list(hole))]


def stack_bb(obs) -> float:
    return (obs.my_stack + obs.my_bet) / max(1, obs.bb)


def is_pair_or_ace(hole) -> bool:
    return hole[0][0] == hole[1][0] or "A" in (hole[0][0], hole[1][0])


class _Scenario(_Moded):
    base_style = "tight"

    def __init__(self, seed=0):
        super().__init__(seed, STARTING_STYLES[self.base_style])
        self.mode = self.base_style
        self.hand_no = 0
        self.regime = "normal"
        self.truth: list[tuple[int, str]] = []
        self.switch_log: list[tuple[int, str]] = []
        self.fixed = False
        self._logged = -1

    def _set_regime(self, r: str) -> None:
        if r != self.regime:
            self.switch_log.append((self.hand_no, r))
        self.regime = r

    def _truth(self, label: str | None = None) -> None:
        if self._logged != self.hand_no:
            self.truth.append((self.hand_no, label or self.regime))
            self._logged = self.hand_no

    def end_hand(self, res):
        super().end_hand(res)
        self.hand_no += 1

    def _jam_or(self, obs, a):
        return bs.all_in(obs) if obs.can_raise else (Action(CALL) if obs.to_call else a)


class PremiumJammer(_Scenario):
    name = "scn_premium_jammer"

    def __init__(self, seed=0, gradual=False):
        super().__init__(seed)
        self.at = self.rng.randint(15, 35)  # SNG opponents play ~12-70 hands
        self.gradual = gradual

    def act(self, obs):
        self._truth()
        a = super().act(obs)
        if self.regime == "premium" and obs.street == 0 and hand_class(list(obs.hole)) in PREMIUM:
            p = min(1.0, (self.hand_no - self.at) / 30) if self.gradual else 1.0
            if self.rng.random() < p:
                self.mode = "premium jam"
                return self._jam_or(obs, a)
        return a

    def end_hand(self, res):
        super().end_hand(res)
        if not self.fixed and self.hand_no == self.at:
            self._set_regime("premium")


class ShortShover(_Scenario):
    name = "scn_short_shover"
    base_style = "adaptive"

    def act(self, obs):
        short = stack_bb(obs) <= 4.5
        self._truth("short_shove" if short and obs.street == 0 else None)
        a = super().act(obs)
        if short and obs.street == 0 and (is_pair_or_ace(obs.hole) or pct(obs.hole) >= 0.5):
            self.mode = "short-stack shove"
            return self._jam_or(obs, a)
        return a


class TiltSpiral(_Scenario):
    name = "scn_tilt_spiral"
    WIDTH = (0.0, 0.15, 0.30, 0.50, 0.75)  # share of hands jammed pre-flop at each tilt level

    def __init__(self, seed=0):
        super().__init__(seed)
        self.level, self.calm = 0, 0

    def act(self, obs):
        self._truth()
        a = super().act(obs)
        if self.level and obs.street == 0 and pct(obs.hole) >= 1 - self.WIDTH[self.level]:
            self.mode = f"tilt {self.level} jam"
            return self._jam_or(obs, a)
        return a

    def end_hand(self, res):
        super().end_hand(res)
        if self.fixed:
            return
        if res.payoffs[self.seat] <= -10 * res.bb:
            self.level, self.calm = min(4, self.level + 1), 0
        else:
            self.calm += 1
            if self.level and self.calm >= 40:
                self.level, self.calm = self.level - 1, 0
        g = self.level / 4
        t, ag = STARTING_STYLES["tight"], STARTING_STYLES["aggressive"]
        self.genome = {k: t[k] + g * (ag[k] - t[k]) for k in t}
        self.p = {**self.DEFAULTS, **to_params(self.genome)}
        self._set_regime("wide" if self.level else "normal")


class Desperate(_Scenario):
    name = "scn_desperate"

    def __init__(self, seed=0):
        super().__init__(seed)
        self.start = None

    def act(self, obs):
        if self.start is None:
            self.start = obs.my_stack + obs.my_bet + (obs.blinds[obs.seat] if obs.blinds else 0)
        now = obs.my_stack + obs.my_bet
        risk = 0.0 if self.fixed else min(1.0, max(0.0, (1 - now / self.start) / 0.6))
        self._set_regime("wide" if risk >= 0.25 else "normal")
        self._truth()
        a = super().act(obs)
        if risk > 0 and obs.street == 0 and pct(obs.hole) >= 1 - (0.05 + 0.6 * risk):
            self.mode = f"desperate {risk:.2f}"
            return self._jam_or(obs, a)
        return a


class Overbettor(_Scenario):
    name = "scn_overbettor"
    base_style = "aggressive"

    def __init__(self, seed=0):
        super().__init__(seed)
        self.regime = "wide"

    def act(self, obs):
        self._truth()
        a = super().act(obs)
        if obs.street == 0 and obs.can_raise and a.kind == RAISE and self.rng.random() < 0.5:
            return Action(RAISE, max(obs.min_raise_to, min(obs.max_raise_to, int(max(obs.bets) * 4))))
        if obs.street > 0 and obs.to_call == 0 and obs.can_raise and self.rng.random() < 0.55:
            self.mode = "overbet"
            return bs.bet(obs, self.rng.choice([1.5, 2.0]))
        return a


class Mixer(_Scenario):
    name = "scn_mixer"
    base_style = "aggressive"

    def act(self, obs):
        self._truth()
        a = super().act(obs)
        if obs.street > 0 and obs.to_call == 0 and a.kind == RAISE and a.amount < obs.max_raise_to:
            return bs.bet(obs, 1.25)
        return a


class Switcher3(_Scenario):
    """tight -> aggressive -> tight -> ...; aggressive is regime 'wide'."""
    name = "scn_switcher3"

    def __init__(self, seed=0, gradual=False):
        super().__init__(seed)
        self.gradual = gradual
        self.next = self.rng.randint(20, 40)
        self.x, self.target = 0.0, 0.0

    def end_hand(self, res):
        super().end_hand(res)
        if self.fixed:
            return
        self.next -= 1
        if self.next <= 0:
            self.target = 1.0 - self.target
            self.next = self.rng.randint(20, 40)
            self._set_regime("wide" if self.target else "normal")
        step = 1 / 12 if self.gradual else 1.0
        self.x += max(-step, min(step, self.target - self.x))
        t, ag = STARTING_STYLES["tight"], STARTING_STYLES["aggressive"]
        self.genome = {k: t[k] + self.x * (ag[k] - t[k]) for k in t}
        self.p = {**self.DEFAULTS, **to_params(self.genome)}

    def act(self, obs):
        self._truth()
        return super().act(obs)


class Conservative(_Scenario):
    name = "scn_conservative"

    def act(self, obs):
        self._truth()
        a = super().act(obs)
        if obs.street == 0:
            if a.kind == RAISE and obs.can_raise:
                mult = 4.5 if max(obs.bets) <= obs.bb else 4.0
                base = obs.bb if max(obs.bets) <= obs.bb else max(obs.bets)
                return Action(RAISE, max(obs.min_raise_to, min(obs.max_raise_to, int(base * mult))))
            return a
        if a.kind == RAISE:
            a = Action(CALL)
        if obs.to_call > 0.6 * (obs.pot - obs.to_call) and pct(obs.hole) < 0.9 and obs.can_fold:
            return Action(FOLD)
        return a


class Targeter(_Scenario):
    name = "scn_targeter"
    base_style = "adaptive"

    def act(self, obs):
        self._truth()
        opp = [s for s in range(obs.n_players) if s != obs.seat and obs.active[s]]
        if not self.fixed and obs.street > 0 and len(opp) == 1:
            ps = self.model.get(obs.players[opp[0]])
            ftb = ps.est("fold_to_bet") if ps.hands >= 15 else 0.45
            bluff = min(0.4, max(0.0, 0.15 + (ftb - 0.45) * 2.0))
            self.genome = {**STARTING_STYLES["adaptive"], "bluff": bluff, "call": max(-0.08, min(0.08, (0.45 - ftb) * 0.2))}
            self.p = {**self.DEFAULTS, **to_params(self.genome)}
            self.mode = "bluff target" if ftb > 0.5 else "value target" if ftb < 0.4 else "adaptive"
        return super().act(obs)


SCN = {"premium_jammer": PremiumJammer, "short_shover": ShortShover, "tilt_spiral": TiltSpiral,
       "desperate": Desperate, "overbettor": Overbettor, "mixer": Mixer, "switcher3": Switcher3,
       "conservative": Conservative, "targeter": Targeter}


def make_scn(spec: str, seed: int):
    kind, *opts = spec.split(",")
    cls = SCN[kind]
    a = cls(seed, gradual=True) if "gradual" in opts and kind in ("premium_jammer", "switcher3") else cls(seed)
    if "fixed" in opts:
        a.fixed = True
        if kind in ("premium_jammer",):
            a.at = 10**9
        if kind == "switcher3":
            a.next = 10**9
    return a
