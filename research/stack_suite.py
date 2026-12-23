"""Stack-strategy test suite (Stack- and Tournament-Aware Strategy; user, 21 Dec 20:58), basic version.

The ten named situations, each across positions, antes (none / 1/8 bb), payout stage (six left, no one paid
yet; four left, the bubble) and the type of the opponents who respond (tight, calling station, aggressive).
A situation is judged by what each root action is WORTH, not by whether it looks sensible:

  for every root action (fold / call or check / open / all in, whichever are legal), R rollouts of the hand
  from that decision: the hero's cards are fixed; players who acted before the hero hold hands drawn from a
  stated range consistent with their action (e.g. a 6 bb shove = the push/fold width for 6 bb); everybody
  else's cards are random; after the root action the agent under test plays its own continuation and the
  responding opponents play theirs. Value = the hero's tournament (ICM) equity at the end of the hand, in
  buy-ins, and chips won, in big blinds, each with a 95% CI.

  The agent's own choice at the root (sampled `choices` times, since agents randomise) is then scored by
  regret = best action's value - value of what the agent chose, in ICM and in chips separately. A regret is
  "clear" only when the best action's lead over the chosen one has a CI above zero.

Limitations of v0: value is end-of-hand ICM, not the rest of the tournament (the SNG gate measures payout);
player images ("a short stack that has folded for an orbit") are not modelled; ranges for earlier actions are
top-X% sets. These are stated so a result is not over-read.

    PYTHONPATH=. python research/stack_suite.py --agents e1b_hu evr --seed 64 --rollouts 200 --out results/stack_suite_64.json
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import random
import statistics
import sys
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.reference import CURRENT  # noqa: E402
from poker.agents.base import Agent  # noqa: E402
from poker.environment.actions import CALL, FOLD, RAISE, Action  # noqa: E402
from poker.environment.game import play_hand  # noqa: E402
from poker.stack_geometry import geometry  # noqa: E402
from poker.strategy.cards import DECK, hand_class  # noqa: E402
from poker.strategy.equity import preflop_percentile_table  # noqa: E402
from poker.strategy.icm import icm  # noqa: E402
from sng.runner import check_seed  # noqa: E402
from tournaments.opponents import make  # noqa: E402

BB = 100
PRIZES6 = (3.0, 1.8, 1.2, 0, 0, 0)
PRIZES4 = (3.0, 1.8, 1.2, 0)
# Seats by PokerKit order, six-handed: 0 SB, 1 BB, 2 UTG, 3 HJ, 4 CO, 5 BTN. Bubble variant drops seats 2 and 3
# (who never act in these situations) -> 4-handed 0 SB, 1 BB, 2 CO, 3 BTN.
# pre: seat -> (first action plan, range width of that seat's hand); plans 'f' 'c' 'a' 'r<bb>'.
# roots: the root actions to value; hero_prefix: the hero's own earlier actions in this hand.
SCENARIOS = {
    "big_vs_five_shorts": dict(stacks=[20, 15, 25, 18, 22, 100], heroes=[5, 4], hands=["K9o", "Q8s", "65s", "A5o"],
                               pre={}, roots=["f", "r2.2", "a"], swap_hero_stack=True),
    "big_vs_big": dict(stacks=[20, 100, 18, 22, 25, 100], heroes=[5], hands=["K9o", "A5o", "76s"], pre={},
                       roots=["f", "r2.2", "a"]),
    "twenty_vs_chip_leader": dict(stacks=[25, 18, 22, 15, 100, 20], heroes=[5], hands=["A9o", "77", "KQo"],
                                  pre={4: ("r2.2", 0.30)}, roots=["f", "c", "a"]),
    "ten_bb_pocket_pair": dict(stacks=[25, 30, 18, 22, 10, 30], heroes=[4, 0], hands=["55", "88"], pre={},
                               roots=["f", "r2.2", "a"], swap_hero_stack=True),
    "five_bb_marginal_ace": dict(stacks=[25, 30, 18, 22, 5, 30], heroes=[4, 5, 0], hands=["A4o", "A7o"], pre={},
                                 roots=["f", "a"], swap_hero_stack=True),
    "two_bb_near_blinds": dict(stacks=[25, 30, 2, 22, 30, 25], heroes=[2], hands=["J6o", "93s", "Q4o"], pre={},
                               roots=["f", "a"]),
    "deuces_cheap_flop_deep": dict(stacks=[25, 100, 18, 22, 100, 30], heroes=[1], hands=["22", "33"],
                                   pre={4: ("r2.2", 0.30)}, roots=["f", "c", "a"]),
    "sevens_vs_short_shove": dict(stacks=[25, 30, 18, 22, 6, 30], heroes=[1, 0], hands=["77"],
                                  pre={4: ("a", None)}, roots=["f", "c"], swap_hero_stack=False),
    "big_open_meets_3bet": dict(stacks=[25, 30, 18, 22, 100, 40], heroes=[4], hands=["A9s", "KJo", "QQ"],
                                pre={5: ("r7", 0.10)}, hero_prefix=["r2.2"], roots=["f", "c", "a"]),
    "short_finally_finds_hand": dict(stacks=[25, 30, 18, 22, 30, 7], heroes=[5], hands=["A8o", "KTs", "55"],
                                     pre={}, roots=["f", "a"]),
}
DEFAULT_SCENARIOS = list(SCENARIOS)
# C3 grid (user 22:12: 77-vs-short-shove leak across effective stacks, positions, stages and opponent ranges).
# Hero 25 bb; shover at CO / BTN / SB with 3-15 bb; shover's true range = push/fold width x range_scale.
SHOVE_GRID = {}
for _bb in (3, 6, 10, 15):
    for _sh, _hero in ((4, 1), (5, 1), (4, 0), (5, 0), (0, 1)):
        for _scale in (0.6, 1.0, 1.6):
            _st = [25, 25, 18, 22, 30, 30]
            _st[_sh] = _bb
            _st[_hero] = 25
            SHOVE_GRID[f"shove_{_bb}bb_s{_sh}_h{_hero}_x{_scale}"] = dict(
                stacks=_st, heroes=[_hero], hands=["22", "55", "77", "99", "A5o", "KTs"],
                pre={_sh: ("a", None)}, roots=["f", "c"], range_scale=_scale)
SCENARIOS.update(SHOVE_GRID)
# Milestone 5 audit grid (user 22 Dec 15:06): FIRST-IN decisions (everyone before the hero folds) across the
# hero's effective stack, position, stage and responders. Covers open-shove / open / fold and, from the small
# blind, the spot with the big blind still to act (roots include completing, "c").
OPEN_HANDS = ["A2o", "A8o", "K7o", "K9s", "Q8o", "J9s", "T7s", "86s", "66", "33", "K3o", "Q5s"]
OPEN_GRID = {}
for _bb in (5, 8, 11, 15, 20):
    for _hero in (3, 4, 5, 0):  # HJ, CO, BTN, SB
        _st = [20, 25, 18, 22, 30, 16]
        _st[_hero] = _bb
        _roots = ["f", "c", "r2.2", "a"] if _hero == 0 else ["f", "r2.2", "a"]
        OPEN_GRID[f"open_{_bb}bb_h{_hero}"] = dict(
            stacks=_st, heroes=[_hero], hands=OPEN_HANDS, roots=_roots, first_in=True,
            pre={s: ("f", 1.0) for s in ((2, 3, 4, 5)[: (2, 3, 4, 5).index(_hero)] if _hero else (2, 3, 4, 5))})
SCENARIOS.update(OPEN_GRID)
ANTES = (0.0, 0.125)
STAGES = ("six_left", "bubble")
OPPONENTS = ("style:tight", "weak:station", "style:aggressive")


def _pct():
    return preflop_percentile_table()


def stable_seed(*parts) -> int:
    """Seed that is the same in every interpreter run (Python's hash() of a str is salted per process)."""
    return int.from_bytes(hashlib.sha256(repr(parts).encode()).digest()[:4], "big")


def hand_for(cls: str, dead: set, rng) -> list[str]:
    r1, r2 = cls[0], cls[1]
    suits = "shdc"
    for _ in range(200):
        if r1 == r2:
            a, b = rng.sample(suits, 2)
        elif cls.endswith("s"):
            a = b = rng.choice(suits)
        else:
            a, b = rng.sample(suits, 2)
        h = [r1 + a, r2 + b]
        if not (set(h) & dead):
            return h
    raise RuntimeError("no combo")


def range_hand(width: float, dead: set, rng) -> list[str]:
    pct = _pct()
    live = [c for c in DECK if c not in dead]
    for _ in range(10000):
        h = rng.sample(live, 2)
        if pct[hand_class(h)] >= 1 - width:
            return h
    return rng.sample(live, 2)


class Seat(Agent):
    """Plays a scripted plan for its first `len(plans)` decisions, then delegates (forced root for the hero)."""

    def __init__(self, plans, then, stop_at=None):
        super().__init__(0)
        self.plans, self.then, self.k, self.stop_at = list(plans), then, 0, stop_at
        self.obs = None

    def act(self, obs):
        k = self.k
        self.k += 1
        if self.stop_at is not None and k == self.stop_at:
            self.obs = obs
            raise _Stop
        if k < len(self.plans):
            return plan_action(self.plans[k], obs)
        return self.then.act(obs)

    def end_hand(self, res):
        if self.then is not None:
            self.then.end_hand(res)


class _Stop(Exception):
    pass


def plan_action(p, obs):
    if p == "f":
        return Action(FOLD) if obs.can_fold and obs.to_call > 0 else Action(CALL)
    if p == "c":
        return Action(CALL)
    if p == "a":
        return Action(RAISE, obs.max_raise_to) if obs.can_raise else Action(CALL)
    amt = int(float(p[1:]) * obs.bb)
    if not obs.can_raise:
        return Action(CALL)
    return Action(RAISE, max(obs.min_raise_to, min(obs.max_raise_to, amt)))


def layout(sc, hero, stage):
    stacks = list(sc["stacks"])
    if sc.get("swap_hero_stack"):  # the hero keeps the scenario's hero stack whatever its seat
        h0 = sc["heroes"][0]
        stacks[h0], stacks[hero] = stacks[hero], stacks[h0]
    pre = dict(sc["pre"])
    if stage == "bubble":
        keep = [s for s in range(6) if s not in (2, 3)]
        if sc.get("first_in"):  # seats 2 and 3 do not exist at the bubble: they simply never act
            pre = {k: v for k, v in pre.items() if k not in (2, 3)}
        if hero in (2, 3) or any(s in (2, 3) for s in pre):
            return None
        m = {s: i for i, s in enumerate(keep)}
        return [stacks[s] for s in keep], m[hero], {m[s]: v for s, v in pre.items()}, PRIZES4
    return stacks, hero, pre, PRIZES6


def deal(n, hero, hole, pre, rng):
    dead = set(hole)
    holes = {hero: list(hole)}
    for s, (_p, w) in pre.items():
        holes[s] = range_hand(w if w is not None else 1.0, dead, rng)
        dead |= set(holes[s])
    rest = [c for c in DECK if c not in dead]
    rng.shuffle(rest)
    deck = []
    for s in range(n):
        deck += holes[s] if s in holes else [rest.pop(), rest.pop()]
    return deck + rest


def shove_width_for(stack_bb, seat=None, n=6, scale=1.0):
    from poker.agents.icm0 import position, shove_width
    return shove_width(stack_bb, position(seat, n) if seat is not None else "BTN", scale)


def _responder(opp, seat, r):
    """`field:<name>` = each non-hero seat plays a spec drawn from that Level 1 field (milestone 5 re-check:
    judge decisions against the populations L1.1 is actually measured on); otherwise opp itself."""
    if opp.startswith("field:"):
        from research.level1_fields import FIELDS
        return r.choice(FIELDS[opp[6:]])
    return opp


def run_variant(job):
    (name, hero_seat, cls, ante, stage, opp, agents, R, choices, seed) = job
    sc = SCENARIOS[name]
    lay = layout(sc, hero_seat, stage)
    if lay is None:
        return None
    stacks_bb, hero, pre, prizes = lay
    n = len(stacks_bb)
    scale = sc.get("range_scale", 1.0)
    pre = {s: (p, w if w is not None else shove_width_for(stacks_bb[s], s, n, scale)) for s, (p, w) in pre.items()}
    stacks = [int(x * BB) for x in stacks_bb]
    ctx = {"entrants": 6, "left": n, "prizes": list(prizes), "paid": 3, "buy_in": 1.0, "level": 3, "hand_no": 30,
           "hands_per_level": 10, "hands_left_in_level": 10, "next_level": [BB, 2 * BB, int(ante * 2 * BB)],
           "total_chips": sum(stacks)}
    rng = random.Random(stable_seed(seed, name, hero_seat, cls, ante, stage, opp))
    prefix = sc.get("hero_prefix", [])
    icm_start = icm(stacks, list(prizes))[hero]
    out = {"scenario": name, "range_scale": scale, "shover_bb": [stacks_bb[s] for s in pre][0] if pre else None,
           "hero_seat": hero_seat, "hand": cls, "ante_bb": ante, "stage": stage, "opponents": opp,
           "n": n, "agents": {}}

    def one(agent_spec, root, r_seed):
        r = random.Random(r_seed)
        hole = hand_for(cls, set(), r)
        deck = deal(n, hero, hole, pre, r)
        seats = []
        for s in range(n):
            if s == hero:
                then = make(agent_spec, r.randrange(2**31))
                plans = prefix + ([root] if root is not None else [])
                seats.append(Seat(plans, then, stop_at=len(prefix) if root is None else None))
            else:
                seats.append(Seat([pre[s][0]] if s in pre else [], make(_responder(opp, s, r), r.randrange(2**31))))
        try:
            rec = play_hand(seats, deck, sb=BB // 2, bb=BB, ante=int(ante * BB), stacks=stacks, tournament=True,
                            context=ctx)
        except _Stop:
            return seats[hero].obs
        end = [stacks[s] + rec.payoffs[s] for s in range(n)]
        alive = [max(0, e) for e in end]
        if alive[hero] <= 0:
            u = float(prizes[sum(1 for e in alive if e > 0)])
        else:
            u = icm(alive, list(prizes))[hero]
        return u - icm_start, rec.payoffs[hero] / BB

    geo = None
    for spec in agents:
        vals = {}
        for root in sc["roots"]:
            res = [one(spec, root, rng.randrange(2**62)) for _ in range(R)]
            us, cs = [x[0] for x in res], [x[1] for x in res]
            vals[root] = {"icm": _ci(us), "chips_bb": _ci(cs), "_u": us}
        picks = {}
        for _ in range(choices):
            obs = one(spec, None, rng.randrange(2**62))
            if geo is None:
                geo = geometry(obs)
            ag = make(spec, rng.randrange(2**31))
            a = ag.act(obs)
            key = _classify(a, obs, sc["roots"])
            picks[key] = picks.get(key, 0) + 1
        best_icm = max(vals, key=lambda k: vals[k]["icm"]["mean"])
        best_chips = max(vals, key=lambda k: vals[k]["chips_bb"]["mean"])
        regret, regret_chips, clear = 0.0, 0.0, False
        for k, c in picks.items():
            if k not in vals:
                continue
            d = [a - b for a, b in zip(vals[best_icm]["_u"], vals[k]["_u"])]  # independent rollouts: approx
            regret += c / choices * (vals[best_icm]["icm"]["mean"] - vals[k]["icm"]["mean"])
            regret_chips += c / choices * (vals[best_chips]["chips_bb"]["mean"] - vals[k]["chips_bb"]["mean"])
            m, lo = statistics.mean(d), statistics.mean(d) - 1.96 * statistics.pstdev(vals[best_icm]["_u"] + vals[k]["_u"]) * (2 / len(d)) ** 0.5
            clear |= k != best_icm and lo > 0 and c / choices >= 0.5
        for v in vals.values():
            v.pop("_u")
        out["agents"][spec] = {"values": vals, "choice": picks, "best_icm": best_icm, "best_chips": best_chips,
                               "regret_icm": round(regret, 4), "regret_chips_bb": round(regret_chips, 3),
                               "clear_mistake": clear}
    out["geometry"] = {"me_bb": geo["me_bb"], "me_band": geo["me_band"], "chip_leader": geo["chip_leader"],
                       "opponents": {s: {k: v for k, v in o.items() if k in ("eff_bb", "band", "pressure")}
                                     for s, o in geo["opponents"].items()}} if geo else None
    return out


def _classify(a, obs, roots):
    if a.kind == FOLD:
        return "f"
    if a.kind == CALL:
        return "c" if "c" in roots else "f" if obs.to_call == 0 else "c"
    if a.amount >= obs.max_raise_to or a.amount >= 0.6 * (obs.my_stack + obs.my_bet):
        return "a"
    rs = [r for r in roots if r.startswith("r")]
    return rs[0] if rs else "a"


def _ci(v):
    m = statistics.mean(v)
    h = 1.96 * statistics.pstdev(v) / len(v) ** 0.5 if len(v) > 1 else 0.0
    return {"mean": round(m, 4), "ci95": [round(m - h, 4), round(m + h, 4)]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--agents", nargs="+", default=[CURRENT])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--rollouts", type=int, default=200)
    ap.add_argument("--choices", type=int, default=20)
    ap.add_argument("--scenarios", nargs="+", default=DEFAULT_SCENARIOS)
    ap.add_argument("--grid", choices=["shove", "open"], help="run a generated grid: C3 shove response, or the milestone 5 first-in audit grid")
    ap.add_argument("--opponents", nargs="+", default=list(OPPONENTS))
    ap.add_argument("--antes", nargs="+", type=float, default=list(ANTES))
    ap.add_argument("--stages", nargs="+", default=list(STAGES))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--confirm", action="store_true", help="frozen confirmation on a fresh confirm seed")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    check_seed(a.seed, allow_confirm=a.confirm)
    if a.grid == "shove":
        a.scenarios = list(SHOVE_GRID)
    elif a.grid == "open":
        a.scenarios = list(OPEN_GRID)
    jobs = []
    for name in a.scenarios:
        sc = SCENARIOS[name]
        for hero, cls, ante, stage, opp in itertools.product(sc["heroes"], sc["hands"], a.antes, a.stages, a.opponents):
            jobs.append((name, hero, cls, ante, stage, opp, a.agents, a.rollouts, a.choices, a.seed))
    rows = []
    with Pool(a.workers) as p:
        for r in p.imap_unordered(run_variant, jobs):
            if r is None:
                continue
            rows.append(r)
            ag = " | ".join(f"{s}: pick {max(v['choice'], key=v['choice'].get)} best {v['best_icm']} "
                            f"regret {v['regret_icm']:+.4f}{' CLEAR' if v['clear_mistake'] else ''}"
                            for s, v in r["agents"].items())
            print(f"{r['scenario']:26s} s{r['hero_seat']} {r['hand']:4s} ante {r['ante_bb']} {r['stage']:8s} "
                  f"{r['opponents']:16s} {ag}", flush=True)
    summary = {}
    for spec in a.agents:
        by = {}
        for r in rows:
            v = r["agents"][spec]
            b = by.setdefault(r["scenario"], {"variants": 0, "regret_icm": 0.0, "clear_mistakes": 0})
            b["variants"] += 1
            b["regret_icm"] += v["regret_icm"]
            b["clear_mistakes"] += int(v["clear_mistake"])
        for b in by.values():
            b["mean_regret_icm"] = round(b.pop("regret_icm") / b["variants"], 4)
        summary[spec] = by
    res = {"seed": a.seed, "seeding": "sha256/1", "rollouts": a.rollouts, "choices": a.choices, "summary": summary, "rows": rows,
           "limitations": ["end-of-hand ICM, not the rest of the tournament", "no player images",
                           "earlier actions' ranges are top-X% sets", "regret CI treats rollouts as independent"]}
    print(json.dumps(summary, indent=1))
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
