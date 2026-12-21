"""Level 1 step 2A: one unified, immutable situation object per decision.

`build(obs)` turns an `Obs` (public information plus the acting seat's own hole cards, nothing else) into a
frozen `Situation`: positions and action order, stacks, effective stacks against each opponent, pot, SPR,
forced bets, players left, tournament stage and clock. Every later stage of the decision process reads this
object instead of re-deriving the same facts from `Obs`, `ICM0` and E1-A separately.

`build` checks the observation for internal consistency and raises `SituationError` on anything it cannot
trust (wrong actor, chips that do not add up, impossible all-in state, history that disagrees with the
bets, invalid cards). `verify(sit, state)` compares a built situation with PokerKit's own state, field by
field; the harness calls it on every decision when checking is on (Level 1 spec, addition A).

Conventions (Level 1 spec, frozen 21 December 2026):
- Chips "behind" = chips not yet in the pot. Effective stack against an opponent = min(ours, theirs) behind.
- Bands are closed below, open above: [0,5) [5,10) [10,15) [15,25) [25,40) [40,60) [60,inf) big blinds.
- A multiway pot has no single effective stack: `eff` keeps every opponent; `eff_largest` (primary
  slice) and `eff_smallest` (diagnostic) are taken over opponents still holding cards.
- Seats are PokerKit indices: 0 = small blind ... n-1 = button; heads-up 1 = button/small blind, 0 = big blind.
"""
from __future__ import annotations

from dataclasses import dataclass

from .environment.observations import Obs

EDGES = (0, 5, 10, 15, 25, 40, 60)
BANDS = ("0-5", "5-10", "10-15", "15-25", "25-40", "40-60", "60+")
SEAT_NAMES_6 = ("SB", "BB", "UTG", "HJ", "CO", "BTN")
RANKS, SUITS = set("23456789TJQKA"), set("cdhs")


class SituationError(ValueError):
    """The observation cannot be trusted. The caller must take a verified legal action or stop."""

    def __init__(self, kind: str, detail: str):
        super().__init__(f"{kind}: {detail}")
        self.kind, self.detail = kind, detail  # kind: actor | accounting | allin | history | observation | pokerkit

    def __reduce__(self):  # picklable across worker processes
        return (SituationError, (self.kind, self.detail))


def band(bb: float) -> str:
    k = 0
    for i, e in enumerate(EDGES):
        if bb >= e:
            k = i
    return BANDS[k]


def seat_name(seat: int, n: int) -> str:
    """Position name for PokerKit index `seat` at an n-handed table (heads-up: BTN / BB)."""
    if n == 2:
        return "BTN" if seat == 1 else "BB"
    if n == 6:
        return SEAT_NAMES_6[seat]
    names = {0: "SB", 1: "BB", n - 1: "BTN"}
    if n >= 4:
        names[n - 2] = "CO"
    if n == 5:
        names[2] = "HJ"
    return names[seat]


def action_order(n: int, street: int) -> tuple[int, ...]:
    """Acting order of PokerKit indices on a street."""
    if n == 2:
        return (1, 0) if street == 0 else (0, 1)
    if street == 0:
        return tuple(range(2, n)) + (0, 1)
    return tuple(range(n))


@dataclass(frozen=True)
class Opponent:
    seat: int
    name: str  # public screen name
    position: str
    in_hand: bool  # still holding cards
    all_in: bool
    stack: int  # chips behind
    bet: int  # chips in front on this street
    eff: int  # effective stack against us, chips behind
    eff_bb: float
    band: str


@dataclass(frozen=True)
class Situation:
    # who and where
    seat: int
    n: int
    position: str
    street: int
    hole: tuple[str, ...]  # our own two cards (never anyone else's)
    board: tuple[str, ...]
    order: tuple[int, ...]  # acting order this street
    to_act_after: tuple[int, ...]  # opponents who still act before the street closes if we check or call
    in_position: bool  # we act last post-flop among players holding cards
    # chips
    bb: int
    sb: int
    ante: int
    pot: int
    to_call: int
    my_bet: int
    my_stack: int
    my_stack_bb: float
    pot_odds: float  # to_call / (pot + to_call); 0 when checking is free
    opponents: tuple[Opponent, ...]
    n_in_hand: int  # players holding cards, us included
    multiway: bool
    eff_largest: int  # max effective stack over opponents holding cards (primary slice)
    eff_smallest: int  # min effective stack over opponents holding cards (diagnostic)
    eff_largest_bb: float
    eff_smallest_bb: float
    band: str  # band of eff_largest
    band_smallest: str
    own_band: str  # band of our own stack behind
    spr: float  # eff_largest / pot after we call (inf if pot is 0)
    # betting so far
    raises_this_street: int
    last_aggressor: int | None  # seat of the last raise this hand
    facing_allin: bool
    # legal actions
    can_fold: bool
    can_check: bool
    can_raise: bool
    min_raise_to: int
    max_raise_to: int
    # tournament (None / 0 in cash games)
    tournament: bool
    left: int
    paid: int
    stage: str  # early | middle | bubble | itm | heads_up | cash
    level: int
    hands_left_in_level: int
    next_bb: int
    my_stack_next_bb: float  # our stack in big blinds after the next blind increase
    prizes: tuple[float, ...]


def _check_cards(cards, what):
    for c in cards:
        if not (isinstance(c, str) and len(c) == 2 and c[0] in RANKS and c[1] in SUITS):
            raise SituationError("observation", f"invalid card {c!r} in {what}")


def build(obs: Obs) -> Situation:
    """Situation from an observation, or SituationError if the observation is not self-consistent."""
    n, me, st = obs.n_players, obs.seat, obs.street
    # observation shape
    if not (2 <= n <= 10) or not (0 <= me < n):
        raise SituationError("observation", f"seat {me} of {n}")
    for name, arr in (("stacks", obs.stacks), ("bets", obs.bets), ("active", obs.active), ("players", obs.players)):
        if len(arr) != n:
            raise SituationError("observation", f"{name} has {len(arr)} entries for {n} players")
    if not 0 <= st <= 3 or len(obs.board) != (0, 3, 4, 5)[st]:
        raise SituationError("observation", f"street {st} with {len(obs.board)} board cards")
    if len(obs.hole) != 2:
        raise SituationError("observation", "hole cards")
    _check_cards(obs.hole, "hole")
    _check_cards(obs.board, "board")
    if len(set(obs.hole) | set(obs.board)) != 2 + len(obs.board):
        raise SituationError("observation", "duplicate card")
    if obs.bb <= 0 or any(s < 0 for s in obs.stacks) or any(b < 0 for b in obs.bets):
        raise SituationError("accounting", "negative chips or big blind")
    # actor
    if not obs.active[me]:
        raise SituationError("actor", "acting seat has folded")
    if obs.stacks[me] == 0:
        raise SituationError("allin", "acting seat is all-in")
    if obs.button != n - 1:
        raise SituationError("actor", f"button {obs.button} is not index {n - 1}")
    if obs.history:
        last = obs.history[-1]
        if last.street == st and last.seat == me and not _reopened(obs):
            raise SituationError("actor", "same seat acts twice in a row")
    # accounting
    if obs.stacks[me] != obs.my_stack or obs.bets[me] != obs.my_bet:
        raise SituationError("accounting", "my_stack / my_bet disagree with the arrays")
    if obs.pot < sum(obs.bets):
        raise SituationError("accounting", f"pot {obs.pot} smaller than bets {sum(obs.bets)}")
    want = min(max(obs.bets) - obs.my_bet, obs.my_stack)
    if obs.to_call != want:
        raise SituationError("accounting", f"to_call {obs.to_call}, bets imply {want}")
    if obs.start_stacks is not None:
        total_start = sum(obs.start_stacks)
        if total_start != sum(obs.stacks) + obs.pot:
            raise SituationError("accounting", f"chips {sum(obs.stacks) + obs.pot} != start {total_start}")
    # all-in / betting state
    live = [i for i in range(n) if obs.active[i]]
    if len(live) < 2:
        raise SituationError("allin", "fewer than two players hold cards")
    # (PokerKit may still ask us to act when every opponent is all-in, e.g. a short big blind all-in for
    # less than a full blind: checking is then free. Who acts is PokerKit's decision, verified below.)
    if obs.can_raise and not (0 < obs.min_raise_to <= obs.max_raise_to <= obs.my_stack + obs.my_bet):
        raise SituationError("accounting", "raise bounds")
    # history agrees with this street's bets
    folded = {e.seat for e in obs.history if e.kind == "f"}
    if any(obs.active[s] for s in folded) or any(not obs.active[s] and s not in folded for s in range(n)):
        raise SituationError("history", "folds in history disagree with active players")
    raises = [e for e in obs.history if e.street == st and e.kind == "r"]
    for e in raises:
        if e.amount > obs.bets[e.seat] and obs.active[e.seat]:
            raise SituationError("history", f"seat {e.seat} raised to {e.amount}, bet shows {obs.bets[e.seat]}")

    bb = obs.bb
    order = action_order(n, st)
    k = order.index(me)
    after = tuple(s for s in order[k + 1:] if obs.active[s] and obs.stacks[s] > 0)
    post = action_order(n, 1)
    in_pos = max((post.index(s) for s in live), default=0) == post.index(me)

    opps = []
    for s in range(n):
        if s == me:
            continue
        eff = min(obs.stacks[me], obs.stacks[s])
        opps.append(Opponent(s, obs.players[s], seat_name(s, n), obs.active[s],
                             obs.active[s] and obs.stacks[s] == 0, obs.stacks[s], obs.bets[s], eff,
                             eff / bb, band(eff / bb)))
    holding = [o for o in opps if o.in_hand]
    hi = max(o.eff for o in holding)
    lo = min(o.eff for o in holding)
    pot_after = obs.pot + obs.to_call
    last_aggr = next((e.seat for e in reversed(obs.history) if e.kind == "r"), None)
    facing_allin = obs.to_call > 0 and any(o.all_in and o.bet > obs.my_bet for o in holding)

    t = obs.tournament or {}
    is_t = bool(t)
    left = t.get("left", n) if is_t else 0
    paid = t.get("paid", 0) if is_t else 0
    if not is_t:
        stage = "cash"
    elif left == 2:
        stage = "heads_up"
    elif left <= paid:
        stage = "itm"
    elif left == paid + 1:
        stage = "bubble"
    else:
        total = t.get("total_chips", sum(obs.stacks) + obs.pot)
        stage = "early" if total / left / bb >= 25 else "middle"
    nxt = t.get("next_level", [obs.sb, bb, obs.ante]) if is_t else [obs.sb, bb, obs.ante]
    return Situation(
        seat=me, n=n, position=seat_name(me, n), street=st, hole=tuple(obs.hole), board=tuple(obs.board), order=order, to_act_after=after, in_position=in_pos,
        bb=bb, sb=obs.sb, ante=obs.ante, pot=obs.pot, to_call=obs.to_call, my_bet=obs.my_bet,
        my_stack=obs.my_stack, my_stack_bb=obs.my_stack / bb,
        pot_odds=obs.to_call / pot_after if obs.to_call else 0.0,
        opponents=tuple(opps), n_in_hand=len(live), multiway=len(live) > 2,
        eff_largest=hi, eff_smallest=lo, eff_largest_bb=hi / bb, eff_smallest_bb=lo / bb,
        band=band(hi / bb), band_smallest=band(lo / bb), own_band=band(obs.my_stack / bb),
        spr=hi / pot_after if pot_after else float("inf"),
        raises_this_street=len(raises), last_aggressor=last_aggr, facing_allin=facing_allin,
        can_fold=obs.can_fold, can_check=obs.to_call == 0, can_raise=obs.can_raise,
        min_raise_to=obs.min_raise_to, max_raise_to=obs.max_raise_to,
        tournament=is_t, left=left, paid=paid, stage=stage, level=t.get("level", 0) if is_t else 0,
        hands_left_in_level=t.get("hands_left_in_level", 0) if is_t else 0,
        next_bb=int(nxt[1]) if is_t else bb,
        my_stack_next_bb=obs.my_stack / int(nxt[1]) if is_t else obs.my_stack / bb,
        prizes=tuple(t.get("prizes", ())) if is_t else (),
    )


def as_record(sit: Situation) -> dict:
    """Compact JSON-safe form stored with each decision (decision records, audits)."""
    from dataclasses import asdict
    d = asdict(sit)
    d["opponents"] = [asdict(o) for o in sit.opponents]
    if d["spr"] == float("inf"):
        d["spr"] = None
    return d


def _reopened(obs: Obs) -> bool:
    """A seat may act twice in a row on a street only if everyone between has folded or is all-in."""
    last = obs.history[-1]
    others = [s for s in range(obs.n_players) if s != last.seat and obs.active[s] and obs.stacks[s] > 0]
    return not others


def verify(sit: Situation, state) -> None:
    """Compare a situation with PokerKit's state at the same decision. Raises SituationError('pokerkit')."""
    checks = [
        ("actor", sit.seat, state.actor_index),
        ("street", sit.street, state.street_index),
        ("pot", sit.pot, state.total_pot_amount),
        ("to_call", sit.to_call, state.checking_or_calling_amount),
        ("my_stack", sit.my_stack, state.stacks[sit.seat]),
        ("my_bet", sit.my_bet, state.bets[sit.seat]),
        ("can_raise", sit.can_raise, bool(state.can_complete_bet_or_raise_to())),
    ]
    for o in sit.opponents:
        checks += [(f"stack[{o.seat}]", o.stack, state.stacks[o.seat]), (f"bet[{o.seat}]", o.bet, state.bets[o.seat]),
                   (f"in_hand[{o.seat}]", o.in_hand, bool(state.statuses[o.seat]))]
    if sit.can_raise:
        checks += [("min_raise_to", sit.min_raise_to, state.min_completion_betting_or_raising_to_amount),
                   ("max_raise_to", sit.max_raise_to, state.max_completion_betting_or_raising_to_amount)]
    bad = [f"{k} {a} != pokerkit {b}" for k, a, b in checks if a != b]
    if bad:
        raise SituationError("pokerkit", "; ".join(bad))
