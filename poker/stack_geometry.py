"""Stack- and Tournament-Aware Strategy: shared foundation (user, 21 Dec 20:58), basic version.

A hand's value is not fixed; it depends on stack geometry and tournament circumstances. This module computes,
for one decision, the quantities every decision component (M4) and tournament component (M6) should read from
one place instead of recomputing or ignoring:

  own stack, each opponent's stack, and the EFFECTIVE stack against each opponent (in chips and big blinds)
  who covers whom
  the tournament (ICM) consequence of an all-in against each opponent: equity now (if we fold to a pot of 0
      extra), if we win it, if we lose it, and the equity share needed to make that all-in break even
      (the "risk premium": above chip-EV pot odds when losing costs more tournament equity than winning gains)
  the same numbers seen from the opponent's side: how costly it is for THEM to call our all-in (pressure we can
      apply to each opponent; a short stack fighting to survive and a big stack differ here)
  a descriptive depth band per opponent (critical < 3 bb, very short 3-7, short 7-15, medium 15-40,
      deep 40+). These are labels for reporting, not decision thresholds.
  implied-odds ratio for speculative calls (effective stack behind / price), the set-mining arithmetic:
      P(flop a set or better with a pocket pair) = 0.118; the call needs (price) < 0.118 x (what we expect to
      win when we hit) - more exactly, a ratio rule is reported, not decided here.

Nothing here decides; it describes. Decisions that use it record its numbers in their reasons.
"""
from __future__ import annotations

from .strategy.icm import icm

P_SET = 0.118  # pocket pair flops a set or better
BANDS = ((3, "critical"), (7, "very short"), (15, "short"), (40, "medium"), (10**9, "deep"))


def band(bb: float) -> str:
    return next(name for lim, name in BANDS if bb < lim)


def _icm_of(stacks, prizes, seat):
    st = [max(0, int(round(s))) for s in stacks]
    if st[seat] <= 0:
        return float(prizes[sum(1 for s in st if s > 0)]) if sum(1 for s in st if s > 0) < len(prizes) else 0.0
    return icm(st, prizes)[seat]


def allin_icm(stacks: list[float], prizes: list[float], me: int, opp: int, dead: float = 0.0) -> dict:
    """ICM for `me` if all in against `opp` (end-of-hand stacks; `dead` = other chips in the pot that go to the
    winner). Returns now / win / lose / needed equity / premium over chip pot odds."""
    E = min(stacks[me], stacks[opp])
    win, lose = list(stacks), list(stacks)
    win[me] += E + dead
    win[opp] -= E
    lose[me] -= E
    lose[opp] += E + dead
    now = _icm_of(stacks, prizes, me)
    uw, ul = _icm_of(win, prizes, me), _icm_of(lose, prizes, me)
    need = (now - ul) / (uw - ul) if uw > ul else 1.0
    chip_need = E / (2 * E + dead) if E > 0 else 0.0
    return {"now": round(now, 4), "win": round(uw, 4), "lose": round(ul, 4), "needed": round(need, 4),
            "chip_needed": round(chip_need, 4), "risk_premium": round(need - chip_need, 4)}


def geometry(obs) -> dict:
    """Stack geometry of one decision. Uses stacks at the START of the hand (before blinds/antes) when known."""
    n, me, bb = obs.n_players, obs.seat, max(1, obs.bb)
    stacks = list(obs.start_stacks) if obs.start_stacks else [obs.stacks[s] + obs.bets[s] for s in range(n)]
    t = obs.tournament
    prizes = list(t["prizes"][: t["left"]]) if t else None
    out = {"me_bb": round(stacks[me] / bb, 2), "me_band": band(stacks[me] / bb),
           "biggest_other_bb": round(max(stacks[s] for s in range(n) if s != me) / bb, 2), "opponents": {}}
    out["chip_leader"] = stacks[me] >= max(stacks)
    for s in range(n):
        if s == me or stacks[s] <= 0:
            continue
        eff = min(stacks[me], stacks[s])
        row = {"stack_bb": round(stacks[s] / bb, 2), "eff_bb": round(eff / bb, 2), "band": band(eff / bb),
               "covers_me": stacks[s] >= stacks[me], "active": bool(obs.active[s])}
        if prizes:
            mine = allin_icm(stacks, prizes, me, s)
            theirs = allin_icm(stacks, prizes, s, me)
            row["my_allin"] = mine
            row["their_allin"] = theirs  # their needed equity to call our all-in: our pressure on them
            row["pressure"] = theirs["risk_premium"]
        out["opponents"][s] = row
    return out


def implied_ratio(to_call: int, eff_behind: int) -> float:
    """Effective stack behind / price: the set-mining ratio (descriptive)."""
    return eff_behind / to_call if to_call > 0 else float("inf")


def set_mine_break_even_win(to_call: int) -> float:
    """Chips we must win on average when we flop a set (ignoring when we lose with one) to break even on the call."""
    return to_call * (1 - P_SET) / P_SET
