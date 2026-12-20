"""SNG-ICM0: the first tournament-aware agent (explainable, no learning).

E1-A plays the hand, except where tournament equity matters most, where ICM0 decides by expected
tournament equity instead of chips:

- Push/fold when short (effective stack <= `push_bb` big blinds): with no raise in front, or facing a
  raise, it shoves or folds, whichever has the higher expected equity. Callers behind are modelled as
  calling with the top `w` share of hands, where `w` shrinks as the amount they risk grows.
- Facing an all-in, or a bet/raise that would commit at least `commit` of its stack (preflop or
  postflop), it calls only if eq * U(win) + (1 - eq) * U(lose) > U(fold).

U is the agent's utility of the table's stacks after the hand: Malmuth-Harville ICM equity for the
places still to be paid (`utility="icm"`), or plain chips (`utility="chips"`, the chip-EV twin used as
the control). Heads-up with a top-2 payout ICM is linear in chips, so the two twins play identically.

Simplifications (documented, tested): an all-in is modelled as heads-up between the agent and one
opponent (the first caller, or the bettor); others' chips already in the pot are dead money; a folded
unopened pot goes to the big blind. Everything used is public: stacks, forced bets, actions, prizes.
"""
from __future__ import annotations

from ..environment.actions import CALL, FOLD, RAISE, Action
from ..environment.observations import Obs
from ..strategy import bet_sizing as bs
from ..strategy.icm import icm
from ..strategy.ranges import equity_vs_ranges
from .mathematical import MathematicalAgent

ICM_DEFAULTS = {
    "push_bb": 12.0,     # push/fold below this effective stack (big blinds)
    "commit": 0.33,      # a call of at least this share of the stack is decided by tournament equity
    "call_scale": 1.0,   # multiplies opponents' pot-odds calling width vs a shove (1 = chip-EV rational callers)
    "shove_scale": 1.0,  # opponents' shoving width: w = shove_scale * (1.5 / shove_bb + 0.05) (clamped)
    "margin": 0.0,       # extra expected equity (buy-ins) required to take the riskier option
}


def bb_seat(n: int) -> int:
    return 0 if n == 2 else 1  # heads-up PokerKit seat 1 is the button and posts the small blind


def preflop_order(n: int) -> list[int]:
    """Seats in preflop acting order."""
    return [1, 0] if n == 2 else list(range(2, n)) + [0, 1]


def call_width(price: float, shover_range: float, scale: float = 1.0) -> float:
    """A caller's range vs a shove: hands with chip-EV equity >= `price` against the shover's range."""
    from ..strategy.pushfold import calling_width
    return min(1.0, max(0.02, scale * calling_width(price, shover_range)))


# Assumed share of hands someone shoves with at 10 bb, by position (roughly chip-EV push/fold charts).
SHOVE_AT_10BB = {"UTG": 0.15, "HJ": 0.20, "CO": 0.28, "BTN": 0.40, "SB": 0.55, "BB": 0.40, "HU": 0.70}


def shove_width(shove_bb: float, pos: str = "BTN", scale: float = 1.0) -> float:
    """Estimated shoving range: wider when shorter and later; ~1/sqrt(depth) around the 10 bb anchor."""
    w = SHOVE_AT_10BB.get(pos, 0.3) * (10.0 / max(1.0, shove_bb)) ** 0.5
    return min(1.0, max(0.05, scale * w))


def position(seat: int, n: int) -> str:
    from ..strategy.ranges import seat_name
    return "HU" if n == 2 else seat_name(seat, n)


class ICM0Agent(MathematicalAgent):
    name = "icm0"

    def __init__(self, seed: int = 0, utility: str = "icm", samples: int = 150, params: dict | None = None):
        params = dict(params or {})
        q = {k: params.pop(k) for k in list(params) if k in ICM_DEFAULTS}
        super().__init__(seed, samples=samples, params=params)
        assert utility in ("icm", "chips")
        self.utility = utility
        self.q = {**ICM_DEFAULTS, **q}

    # ------------------------------------------------------------- tournament equity
    def utility_of(self, obs: Obs, stacks: list[float]) -> float:
        """Utility of end-of-hand stacks (by seat of this hand) for this agent, in buy-ins."""
        t = obs.tournament
        if self.utility == "chips" or t is None:
            total = t["total_chips"] if t else sum(stacks)
            pool = sum(t["prizes"]) if t else 1.0
            return stacks[obs.seat] / total * pool
        st = [int(round(s)) for s in stacks]
        if st[obs.seat] <= 0:  # busted this hand: paid the best place still open below the survivors
            return float(t["prizes"][sum(1 for s in st if s > 0)])
        return icm(st, t["prizes"][:t["left"]])[obs.seat]

    def _contrib(self, obs: Obs) -> list[int]:
        return [obs.start_stacks[s] - obs.stacks[s] for s in range(obs.n_players)]

    def allin_outcomes(self, obs: Obs, villain: int) -> tuple[list[float], list[float]]:
        """End stacks if the agent and `villain` get all in and the agent wins / loses (others fold)."""
        c = self._contrib(obs)
        h, v = obs.seat, villain
        H, V = obs.start_stacks[h], obs.start_stacks[v]
        E = min(H, V)
        dead = sum(c[o] for o in range(obs.n_players) if o not in (h, v))
        base = [float(obs.start_stacks[o] - c[o]) for o in range(obs.n_players)]
        win, lose = list(base), list(base)
        win[h], win[v] = H + E + dead, V - E
        lose[h], lose[v] = H - E, V + E + dead
        return win, lose

    def pot_to(self, obs: Obs, winner: int) -> list[float]:
        """End stacks if `winner` takes the pot as it is now and nobody puts in more."""
        c = self._contrib(obs)
        out = [float(obs.start_stacks[o] - c[o]) for o in range(obs.n_players)]
        out[winner] += sum(c)
        return out

    def call_value(self, obs: Obs, villain: int, width: float) -> tuple[float, float, float, float]:
        """(EV of calling all in, EV of folding, equity, equity needed) against a `width` range."""
        win, lose = self.allin_outcomes(obs, villain)
        uw, ul = self.utility_of(obs, win), self.utility_of(obs, lose)
        uf = self.utility_of(obs, self.pot_to(obs, villain))
        eq = equity_vs_ranges(obs.hole, obs.board, [width], self.samples, self.rng)
        need = (uf - ul) / (uw - ul) if uw > ul else 1.0
        return eq * uw + (1 - eq) * ul, uf, eq, need

    # ------------------------------------------------------------- decisions
    def effective_bb(self, obs: Obs) -> float:
        others = [obs.start_stacks[s] for s in range(obs.n_players) if s != obs.seat and obs.active[s]]
        return min(obs.start_stacks[obs.seat], max(others or [0])) / obs.bb

    def act(self, obs: Obs) -> Action:
        if obs.tournament is None or obs.start_stacks is None:
            return super().act(obs)  # cash game: exactly E1-A
        if obs.street == 0:
            return self._preflop_t(obs)
        return self._postflop_t(obs)

    def _preflop_t(self, obs: Obs) -> Action:
        raises = [e for e in obs.street_events() if e.kind == RAISE]
        eff = self.effective_bb(obs)
        villain = raises[-1].seat if raises else bb_seat(obs.n_players)
        facing_allin = bool(raises) and obs.stacks[villain] == 0
        big = obs.to_call > 0 and (obs.to_call >= obs.my_stack or
                                   obs.to_call >= self.q["commit"] * (obs.my_stack + obs.my_bet))
        if facing_allin or (big and eff > self.q["push_bb"]) or (obs.to_call >= obs.my_stack > 0):
            shove_bb = (obs.start_stacks[villain] - obs.stacks[villain]) / obs.bb
            return self._icm_call(obs, villain, shove_width(shove_bb, position(villain, obs.n_players),
                                                            self.q["shove_scale"]))
        # Push/fold when short and facing a price (first in, limpers or a raise). The big blind's free option
        # is left to E1-A (checking is not a fold).
        if eff <= self.q["push_bb"] and obs.can_raise and 0 < obs.to_call < obs.my_stack:
            return self._push_or_fold(obs, raises, eff)
        a = super()._preflop(obs)
        self.last["mode"] = "E1-A"
        return a

    def _push_or_fold(self, obs: Obs, raises, eff: float) -> Action:
        n = obs.n_players
        order = preflop_order(n)
        me = order.index(obs.seat)
        raiser = raises[-1].seat if raises else None
        # Who can call a shove: everyone still to act, then players who already put chips in voluntarily.
        acted = {e.seat for e in obs.street_events()}
        callers = [s for s in order[me + 1:] if obs.active[s] and s not in acted]
        callers += [s for s in order[:me] + order[me + 1:] if obs.active[s] and s in acted and s not in callers]
        callers = [s for s in callers if s != obs.seat and obs.stacks[s] > 0]
        steal = self.utility_of(obs, self.pot_to(obs, obs.seat))
        ev_push, p_none = 0.0, 1.0
        detail = []
        c = self._contrib(obs)
        pot = sum(c)
        my_total = obs.start_stacks[obs.seat]
        for s in callers:
            covered = min(my_total, obs.start_stacks[s])  # what each side can lose
            risk = covered - c[s]
            # the caller's price: it adds `risk` to win the pot plus our shove (capped at what it covers)
            price = risk / (pot - c[obs.seat] + min(my_total, covered) + risk) if risk > 0 else 0.0
            w = call_width(price, shove_width(my_total / obs.bb, position(obs.seat, n)), self.q["call_scale"])
            win, lose = self.allin_outcomes(obs, s)
            eq = equity_vs_ranges(obs.hole, [], [w], self.samples, self.rng)
            ev_push += p_none * w * (eq * self.utility_of(obs, win) + (1 - eq) * self.utility_of(obs, lose))
            detail.append((s, round(w, 3), round(eq, 3)))
            p_none *= 1 - w
        ev_push += p_none * steal
        winner = raiser if raiser is not None else bb_seat(n)
        ev_fold = self.utility_of(obs, self.pot_to(obs, winner))
        fold_action = Action(FOLD)
        self.last = {"street": 0, "mode": "push/fold", "eff_bb": round(eff, 1), "ev_push": round(ev_push, 4),
                     "ev_fold": round(ev_fold, 4), "callers": detail}
        if ev_push > ev_fold + self.q["margin"]:
            self.last["why"] = "shove: higher expected tournament equity" if self.utility == "icm" \
                else "shove: higher expected chips"
            return bs.all_in(obs)
        self.last["why"] = "fold/check: shoving loses expected equity"
        return fold_action

    def _icm_call(self, obs: Obs, villain: int, width: float) -> Action:
        ev_call, ev_fold, eq, need = self.call_value(obs, villain, width)
        self.last = {"street": obs.street, "mode": "commit call", "villain_width": round(width, 3),
                     "eq": round(eq, 3), "eq_needed": round(need, 3), "ev_call": round(ev_call, 4),
                     "ev_fold": round(ev_fold, 4)}
        if ev_call > ev_fold + self.q["margin"]:
            self.last["why"] = "call: equity above the tournament price"
            return Action(CALL)
        self.last["why"] = "fold: equity below the tournament price"
        return Action(FOLD)

    def _postflop_t(self, obs: Obs) -> Action:
        a = super()._postflop(obs)
        big = obs.to_call > 0 and (obs.to_call >= obs.my_stack or
                                   obs.to_call >= self.q["commit"] * (obs.my_stack + obs.my_bet))
        if not big or a.kind == RAISE:
            self.last["mode"] = "E1-A"
            return a
        bettor = [e.seat for e in obs.street_events() if e.kind == RAISE][-1]
        eq = self.last.get("eq", 0.0)
        win, lose = self.allin_outcomes(obs, bettor)
        uw, ul = self.utility_of(obs, win), self.utility_of(obs, lose)
        uf = self.utility_of(obs, self.pot_to(obs, bettor))
        need = (uf - ul) / (uw - ul) if uw > ul else 1.0
        self.last.update(mode="commit call", eq_needed=round(need, 3))
        if eq >= need + self.p["call_margin"] + (0.02 if obs.street == 3 else 0.0):
            self.last["why"] = "call: equity above the tournament price"
            return Action(CALL)
        self.last["why"] = "fold: equity below the tournament price"
        return Action(FOLD)

    # E1-A's range code assumes seat 1 is the big blind, which is wrong heads-up (seat 0 is): fixed here.
    def _ranges(self, obs: Obs):
        if obs.n_players != 2:
            return super()._ranges(obs)
        pre = [e for e in obs.history if e.street == 0]
        raisers = [e.seat for e in pre if e.kind == RAISE]
        widths, keeps = [], []
        for s in range(obs.n_players):
            if s == obs.seat or not obs.active[s]:
                continue
            name = obs.players[s]
            raised = s in raisers
            reraised = raised and raisers.index(s) >= 1
            w = self.model.preflop_width(name, raised, reraised)
            if s == 0 and not any(e.seat == s and (e.kind == RAISE or e.to_call > 0) for e in pre):
                w = 1.0
            agg = self.model.get(name).est("agg")
            keep = 1.0
            for e in obs.history:
                if e.street >= 1 and e.seat == s:
                    if e.kind == RAISE:
                        keep *= min(0.8, max(0.3, 0.30 + 0.5 * agg))
                    elif e.kind == CALL and e.to_call > 0:
                        keep *= 0.75
            widths.append(max(0.02, w))
            keep = 1.0 - self.p["narrow"] * (1.0 - keep)
            keeps.append(max(0.05, keep))
        return widths, keeps
