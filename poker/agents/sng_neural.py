"""Tournament neural policy (SNG-T1): the M5 network shape with tournament features added.

Input = the 34 cash-game strategic features (C0 layer 2) + TOURNAMENT_NAMES below, all public:
players left, paid places, bubble / in the money / heads-up flags, own and other stacks in big blinds,
chip share, own ICM equity, ICM risk premium (ICM equity relative to chip share), ante and level timing.
Output = the same six discrete actions, masked by legality (poker/agents/neural.py).

For training the agent records, per decision, what both reward arms need:
  icm_delta   change in its own ICM equity over the hand (buy-ins); a player busted in the hand gets the
              prize of the place it finishes in (as in ICM0)
  hand index  so the trainer can attach the tournament's final payout afterwards (payout arm)
Play time is pure numpy, like NeuralAgent.
"""
from __future__ import annotations

import math

import numpy as np

from ..representation.features import NAMES, FeatureBuilder
from ..strategy.icm import icm
from .base import Agent
from .neural import ACTIONS, feature_samples, forward, legal_mask, to_action

TOURNAMENT_NAMES = [
    "t_left_frac", "t_paid_frac", "t_bubble", "t_itm", "t_heads_up",
    "t_log_my_bb", "t_chip_share", "t_log_avg_bb", "t_log_min_opp_bb", "t_log_max_opp_bb",
    "t_icm_share", "t_icm_premium", "t_ante_frac", "t_level", "t_hands_left_frac", "t_next_bb_ratio",
]
SNG_NAMES = NAMES + TOURNAMENT_NAMES


def hand_icm(obs, stacks) -> float:
    """Own tournament equity (buy-ins) for stacks by seat of this hand; busted -> best place still open."""
    t = obs.tournament
    st = [int(round(s)) for s in stacks]
    if st[obs.seat] <= 0:
        return float(t["prizes"][sum(1 for s in st if s > 0)])
    return icm(st, t["prizes"][:t["left"]])[obs.seat]


def tournament_features(obs, icm_now: float) -> list[float]:
    t = obs.tournament
    bb = obs.bb
    n_left, paid = t["left"], t["paid"]
    st = obs.start_stacks
    me = st[obs.seat]
    opp = [st[s] for s in range(obs.n_players) if s != obs.seat and st[s] > 0] or [0]
    total = t["total_chips"]
    pool = sum(t["prizes"])
    chip_share = me / total
    nb = t["next_level"][1]
    return [
        n_left / t["entrants"], paid / n_left, float(n_left == paid + 1), float(n_left <= paid),
        float(n_left == 2),
        math.log1p(me / bb), chip_share, math.log1p(total / n_left / bb),
        math.log1p(min(opp) / bb), math.log1p(max(opp) / bb),
        icm_now / pool, (icm_now / pool) / max(1e-6, chip_share),
        (obs.ante or 0) / bb, min(1.0, t["level"] / 15), t["hands_left_in_level"] / t["hands_per_level"],
        nb / bb,
    ]


class SNGNeuralAgent(Agent):
    name = "sng_neural"

    def __init__(self, seed: int = 0, weights: dict | None = None, greedy: bool = False, record: bool = False,
                 equity_samples: int | None = None):
        super().__init__(seed)
        self.w = weights
        self.greedy = greedy
        self.record = record
        self.fb = FeatureBuilder(seed + 101, samples=feature_samples(weights, equity_samples))
        self.hand: list = []
        self.hand_no = -1
        self.icm0 = None
        self.obs0 = None
        self.buffer: list = []  # (features, mask, action, logp, value, icm_delta, hand_no)

    def features(self, obs) -> np.ndarray:
        if obs.tournament is None:
            raise ValueError("SNGNeuralAgent plays tournaments only")
        self.fb.rng = self.rng
        if self.obs0 is None:  # first decision of the hand: tournament equity before the hand
            self.obs0 = obs
            self.icm0 = hand_icm(obs, obs.start_stacks)
        x = self.fb.compute(obs)
        return np.concatenate([x, np.asarray(tournament_features(obs, self.icm0), dtype=np.float32)])

    def new_hand(self, seat, n):
        super().new_hand(seat, n)
        self.hand = []
        self.obs0 = None

    def act(self, obs):
        x = self.features(obs)
        self.hand_no = obs.tournament["hand_no"]
        mask = legal_mask(obs)
        logits, v = forward(self.w, x[None])
        logits = np.where(mask, logits[0], -1e9)
        p = np.exp(logits - logits.max())
        p /= p.sum()
        a = int(p.argmax()) if self.greedy else int(self.rng.choices(range(len(p)), weights=p)[0])
        if self.record:
            self.hand.append((x, mask, a, float(np.log(p[a] + 1e-12)), float(v[0])))
        return to_action(obs, a)

    def end_hand(self, result):
        self.fb.end_hand(result)
        if self.record and self.hand:
            o = self.obs0
            after = [o.start_stacks[s] + result.payoffs[s] for s in range(o.n_players)]
            d = hand_icm(o, after) - self.icm0
            self.buffer.extend((x, m, a, lp, v, d, self.hand_no) for x, m, a, lp, v in self.hand)
        self.hand = []


assert len(ACTIONS) == 6
