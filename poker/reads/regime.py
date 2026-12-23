"""Behavioural regime detection and sizing interpretation (M3/M4/M5 named requirement, user 21 Dec 20:54).
Basic versions; the constants are stated priors, to be fitted on data later.

RegimeRead  a per-player mixture over behavioural states, updated hand by hand (a sticky hidden Markov
            filter), instead of a permanent label:
              normal    selective play, ordinary pre-flop sizes
              premium   oversized pre-flop aggression concentrated on premium hands
              wide      uncontrolled aggression: oversized actions with marginal hands (tilt, desperation)
            Evidence per hand: the player's first pre-flop action class (fold / call / raise / oversized, where
            oversized = all-in or a raise to >= 40% of the starting stack or >= 6 bb), read CONDITIONAL ON
            STACK DEPTH: at <= 10 bb a shove is ordinary play for every state, so it moves the mixture far less
            than a 40 bb shove does (a 3.5 bb shove with any pair is not a tell of tilt). Hands shown after an
            oversized action add evidence (premium or not). Old evidence loses influence through the switching
            probability, so a player who changes is followed without being relabelled for good.

SizingRead  per player, how post-flop bet size relates to the hand shown at showdown: for small / medium /
            big bets (< 0.6, 0.6-1.1, > 1.1 x pot), the share of strong (two pair or better) vs weak (high
            card) hands. A size is treated as INFORMATIVE only when this player's strong share differs between
            sizes beyond chance (z >= 1.65, >= 4 shown hands per size); otherwise size is ignored (a deceptive
            sizer or an overbettor is not read as "big = strong").

shove_widths / shove_weights  M4: the range behind a pre-flop shove as a mixture over states, each state a
            top-X% range whose width depends on the shover's stack (normal: the push/fold width for that stack;
            premium: top 3%; wide: at least 55%). `shove_weights` expands it to the 1,326 combos.
"""
from __future__ import annotations

import math
from collections import defaultdict

from ..strategy.fasteval import ID, ev

STATES = ("normal", "premium", "wide")
PRIOR = {"normal": 0.90, "premium": 0.05, "wide": 0.05}
STAY = 0.96  # probability a player keeps its state from one hand to the next
# P(first pre-flop action class | state, band). band "short" = starting stack <= 10 bb.
EMIT = {
    "deep": {"normal": {"f": 0.70, "c": 0.12, "r": 0.17, "o": 0.01},
             "premium": {"f": 0.70, "c": 0.10, "r": 0.15, "o": 0.05},
             "wide": {"f": 0.45, "c": 0.15, "r": 0.15, "o": 0.25}},
    "short": {"normal": {"f": 0.60, "c": 0.05, "r": 0.05, "o": 0.30},
              "premium": {"f": 0.62, "c": 0.05, "r": 0.05, "o": 0.28},
              "wide": {"f": 0.40, "c": 0.05, "r": 0.05, "o": 0.50}},
}
# P(shown hand is premium | oversized action, state, band)
SHOWN_PREMIUM = {"deep": {"normal": 0.45, "premium": 0.90, "wide": 0.08},
                 "short": {"normal": 0.15, "premium": 0.20, "wide": 0.06}}
PREMIUM = {"AA", "KK", "QQ", "AKs", "AKo"}


def _cls(hole) -> str:
    from ..strategy.cards import hand_class
    return hand_class(list(hole))


class _Filter:
    def __init__(self):
        self.p = dict(PRIOR)
        self.n = 0  # hands observed

    def step(self, like: dict) -> None:
        pred = {s: STAY * self.p[s] + (1 - STAY) * PRIOR[s] for s in STATES}
        post = {s: pred[s] * like[s] for s in STATES}
        z = sum(post.values()) or 1.0
        self.p = {s: v / z for s, v in post.items()}
        self.n += 1


def first_preflop_action(res, seat: int, start: int, bb: int) -> str | None:
    """'f', 'c', 'r' or 'o' (oversized) for the player's first voluntary pre-flop action; None if none."""
    for e in res.history:
        if e.street != 0 or e.seat != seat:
            continue
        if e.kind == "r":
            return "o" if (e.amount >= 0.4 * start or e.amount >= 6 * bb) else "r"
        if e.kind == "c" and e.to_call == 0:
            return None  # checked the big blind: no choice revealed
        return e.kind
    return None


class RegimeRead:
    def __init__(self):
        self.f: dict[str, _Filter] = defaultdict(_Filter)
        self.log: list[tuple[str, int, dict]] = []  # (player, hand count, posterior) for scoring
        self.pred: dict[str, list[dict]] = defaultdict(list)  # per player, per hand seen: belief BEFORE that hand

    def update(self, res, start_stacks: list[int] | None) -> None:
        for name in res.players:
            p = self.posterior(name)
            self.pred[name].append({s: STAY * p[s] + (1 - STAY) * PRIOR[s] for s in STATES})
        if not start_stacks:
            return  # this observer got no decision this hand, so has no stack record: no evidence used
        for s, name in enumerate(res.players):
            a = first_preflop_action(res, s, start_stacks[s], res.bb)
            if a is None:
                continue
            band = "short" if start_stacks[s] <= 10 * res.bb else "deep"
            like = {st: EMIT[band][st][a] for st in STATES}
            shown = res.shown[s] if s < len(res.shown) else None
            if a == "o" and shown:
                prem = _cls(shown) in PREMIUM
                like = {st: like[st] * (SHOWN_PREMIUM[band][st] if prem else 1 - SHOWN_PREMIUM[band][st])
                        for st in STATES}
            f = self.f[name]
            f.step(like)
            self.log.append((name, f.n, dict(f.p)))

    def posterior(self, name: str) -> dict:
        return dict(self.f[name].p) if name in self.f else dict(PRIOR)

    def n(self, name: str) -> int:
        return self.f[name].n if name in self.f else 0


# ----------------------------------------------------------------------------------------- sizing
def size_bucket(frac: float) -> str:
    return "small" if frac < 0.6 else "medium" if frac <= 1.1 else "big"


def made_class(hole, board) -> str:
    """'strong' (two pair or better), 'medium' (one pair), 'weak' (high card) on the final board."""
    r = ev([ID[c] for c in list(hole) + list(board)])
    return "strong" if r <= 3325 else "medium" if r <= 6185 else "weak"


class SizingRead:
    def __init__(self):
        self.c: dict = defaultdict(lambda: {b: {"strong": 0, "medium": 0, "weak": 0}
                                             for b in ("small", "medium", "big")})

    def update(self, res) -> None:
        if len(res.board) < 5:
            return
        for s, name in enumerate(res.players):
            shown = res.shown[s] if s < len(res.shown) else None
            if not shown:
                continue
            cls = made_class(shown, res.board)
            seen = set()
            for e in res.history:
                if e.street > 0 and e.seat == s and e.kind == "r" and e.to_call == 0 and e.street not in seen:
                    seen.add(e.street)
                    frac = e.amount / max(1, e.pot_before)
                    self.c[name][size_bucket(frac)][cls] += 1

    def read(self, name: str) -> dict:
        """Per bucket: n and strong share; `informative`: whether strong share differs across sizes."""
        out, rates = {}, {}
        for b, d in self.c[name].items():
            n = sum(d.values())
            out[b] = {"n": n, "strong": round((d["strong"] + 0.5 * d["medium"] + 1) / (n + 2), 3)}
            if n >= 4:
                rates[b] = ((d["strong"] + 0.5 * d["medium"]) / n, n)
        informative = False
        ks = list(rates)
        for i in range(len(ks)):
            for j in range(i + 1, len(ks)):
                (p1, n1), (p2, n2) = rates[ks[i]], rates[ks[j]]
                p = (p1 * n1 + p2 * n2) / (n1 + n2)
                se = math.sqrt(max(1e-9, p * (1 - p) * (1 / n1 + 1 / n2)))
                if abs(p1 - p2) / se >= 1.65:
                    informative = True
        out["informative"] = informative
        return out


# ----------------------------------------------------------------------------------------- M4 shove range
def shove_widths(post: dict, shove_bb: float, normal_width: float) -> dict:
    """Top-X% width of each state's shoving range at this stack depth."""
    return {"normal": normal_width,
            "premium": 0.03 if shove_bb > 10 else max(0.03, 0.5 * normal_width),
            "wide": max(0.55, normal_width)}


def shove_weights(post: dict, widths: dict, pct_of) -> list[float]:
    """Weights over the 1,326 combos (order of poker.reads.ranges.combos) for the mixture range."""
    from .ranges import combos
    out = []
    for h, pct in combos():
        w = 0.0
        for s in STATES:
            if pct >= 1 - widths[s]:
                w += post[s] / max(1e-6, widths[s])
        out.append(w)
    z = sum(out) or 1.0
    return [x / z for x in out]


def entropy(post: dict) -> float:
    return -sum(p * math.log(p) for p in post.values() if p > 0)
