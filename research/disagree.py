"""Decision disagreement analysis: E1-A (frozen) vs reference bots on identical spots.

E1-A plays its normal seat. At every E1-A decision the reference bots (local SHARINGAN
blueprint, Fullhouse v17) are shown the same observation and their choices are recorded;
they never influence the hand. Each disagreement is then scored by forced-action replay:

* the hand is replayed from its start with copies of every agent (same RNG states, so the
  prefix is identical), the actor's decision is forced to each candidate action, and the
  rest of the hand is played out;
* the hidden hole cards stay exactly as dealt; the not-yet-dealt board cards are re-shuffled
  for runouts 1..K-1 (runout 0 = the real deck); all actions share the same runouts (common
  random numbers);
* payoff = all-in-adjusted chips for the actor (same luck correction as the runner);
* the E1-A action is continued by E1-A; the reference action is scored twice: continued by
  E1-A, and continued by the reference itself.

Cause tests (no outcome and no hidden card used; E1-A is re-run on the same Obs):
* opponent model: opponent model reset to priors (same RNG state) changes the decision;
* equity noise: a different RNG seed for its Monte Carlo equity changes the decision;
* range narrowing: post-flop narrowing of opponent ranges switched off changes the decision;
* otherwise multi-street (flop/turn with SPR >= 1.5) or single-street (river or shallow).
eq_true (equity vs the actual hole cards) is recorded for the dataset only, never for labels.

Classification and verdict rules are frozen in experiments/disagree_prereg.md.
Only chip EV is measured here; tournament (SNG) value is not.
"""
from __future__ import annotations

import argparse
import copy
import gzip
import json
import math
import random
import sys
import time
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.agents.base import Agent  # noqa: E402
from poker.agents.opponent_model import OpponentModel  # noqa: E402
from poker.environment.actions import CALL, FOLD, RAISE, Action  # noqa: E402
from poker.environment.game import play_hand  # noqa: E402
from poker.strategy.equity import showdown_equity  # noqa: E402
from tournaments.opponents import make  # noqa: E402
from tournaments.runner import deck_for  # noqa: E402
from tournaments.seating import rotations  # noqa: E402

PORT = 8090
TABLES = {
    "soft": ["random", "station", "tight", "aggressive", "balanced"],
    "styles": ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"],
    "adversarial": ["baitswitch", "baitswitch", "showbluffer", "showbluffer", "balanced"],
    "5xE1-A": ["mathematical"] * 5,
    "mixed": ["station", "aggressive", f"sharingan:{PORT}", "mathematical", "style:bluffer"],
}
ORIGINAL_TABLES = list(TABLES)
# E1-B attack test (experiments/e1b_attack_prereg.md): five copies of one frozen profile
for _p in ("value", "bluffer", "aggbal", "station", "switch"):
    TABLES[f"p_{_p}"] = [f"profile:{_p}"] * 5
REFS = {"sharingan": f"sharingan:{PORT}", "fullhouse": "fullhouse"}
BB, SB, STACK = 100, 50, 10000
USED = {0: 0, 1: 4, 2: 6, 3: 8}  # board+burn cards dealt before the decision, by street
SIZE_TOL = 0.25  # raise sizes closer than this fraction of the pot count as the same action


def norm(a: Action, obs) -> Action:
    if a.kind == FOLD and not obs.can_fold:
        return Action(CALL)
    if a.kind == RAISE and not obs.can_raise:
        return Action(CALL)
    if a.kind == RAISE:
        return Action(RAISE, max(obs.min_raise_to, min(obs.max_raise_to, int(a.amount))))
    return Action(a.kind)


def same(a: Action, b: Action, obs) -> bool:
    if a.kind != b.kind:
        return False
    if a.kind != RAISE:
        return True
    return abs(a.amount - b.amount) < SIZE_TOL * max(obs.pot, BB)


def astr(a: Action) -> str:
    return f"raise:{a.amount}" if a.kind == RAISE else {FOLD: "fold", CALL: "call"}[a.kind]


class Shadow(Agent):
    """E1-A in its seat; references see the same Obs and their choices are only recorded."""

    def __init__(self, inner, refs):
        self.inner, self.refs = inner, refs
        self.rng = inner.rng
        self.spots: list[dict] = []
        self.k = 0

    def new_hand(self, seat, n):
        self.seat, self.k = seat, 0
        self.inner.new_hand(seat, n)
        for r in self.refs.values():
            if r != "nodelta":
                r.new_hand(seat, n)

    def end_hand(self, result):
        self.inner.end_hand(result)
        for r in self.refs.values():
            if r != "nodelta":
                r.end_hand(result)

    def act(self, obs):
        before = copy.deepcopy(self.inner)
        a = norm(self.inner.act(obs), obs)
        why = dict(self.inner.last)
        refs = {}
        for n, r in self.refs.items():
            if r == "nodelta":  # the actor itself with its E1-B call-margin shift off (same beliefs, same RNG)
                twin = copy.deepcopy(before)
                twin.delta = 0.0
                refs[n] = norm(twin.act(obs), obs)
            else:
                refs[n] = norm(r.act(obs), obs)
        dis = {n: b for n, b in refs.items() if not same(a, b, obs)}
        if dis:
            prior = copy.deepcopy(before)
            prior.model = OpponentModel()
            a_prior = norm(prior.act(obs), obs)
            noise = copy.deepcopy(before)
            noise.rng = random.Random(0xC0FFEE + self.k)
            a_noise = norm(noise.act(obs), obs)
            wide = copy.deepcopy(before)
            wide.p = {**wide.p, "narrow": 0.0}
            a_wide = norm(wide.act(obs), obs)
            self.spots.append({"k": self.k, "obs": obs, "e1a": a, "refs": refs, "dis": list(dis), "why": why,
                               "prior": a_prior, "noise": a_noise, "wide": a_wide})
        self.k += 1
        return a


class Forced(Agent):
    """Replays agent `inner` for the hand, forces decision #k, then hands over to `cont`."""

    def __init__(self, inner, k, action, cont, expect=None):
        self.inner, self.k, self.action, self.cont = inner, k, action, cont
        self.rng = inner.rng
        self.i = 0
        self.expect = expect
        self.mismatch = False

    def new_hand(self, seat, n):
        self.seat = seat
        self.inner.new_hand(seat, n)
        if self.cont is not self.inner:
            self.cont.new_hand(seat, n)

    def end_hand(self, result):
        pass

    def act(self, obs):
        i, self.i = self.i, self.i + 1
        if i < self.k:
            return self.inner.act(obs)
        if i == self.k:
            e = self.expect
            if e is not None and (obs.board != e.board or obs.pot != e.pot or obs.to_call != e.to_call
                                  or len(obs.history) != len(e.history)):
                self.mismatch = True
            return self.action
        return self.cont.act(obs)


def runout_deck(deck, n, street, j, salt):
    if j == 0:
        return list(deck)
    cut = 2 * n + USED[street]
    rest = deck[cut:]
    random.Random(salt * 7919 + j).shuffle(rest)
    return deck[:cut] + rest


def score(snap, seat, spot, deck, cands, K, salt, ref_makers):
    """EV (bb) of each candidate under each continuation, K common runouts."""
    n = len(snap)
    out = {}
    for key, (action, cont_name) in cands.items():
        vals = []
        for j in range(K):
            agents = copy.deepcopy(snap)
            e1a = agents[seat]
            cont = e1a if cont_name == "e1a" else ref_makers[cont_name]()
            agents[seat] = f = Forced(e1a, spot["k"], action, cont, spot["obs"])
            d = runout_deck(deck, n, spot["obs"].street, j, salt)
            rec = play_hand(agents, d, stack=STACK, sb=SB, bb=BB, allin_samples=300,
                            rng=random.Random(salt + j), players=spot["obs"].players)
            if f.mismatch or f.i <= spot["k"]:
                raise RuntimeError(f"replay prefix diverged at spot {spot['k']} ({key}, runout {j})")
            vals.append(rec.allin_adjusted()[seat] / BB)
        out[key] = vals
    return out


def true_equity(deck, obs, n, samples=400):
    holes = [deck[2 * i:2 * i + 2] if obs.active[i] else None for i in range(n)]
    return showdown_equity(holes, obs.board, samples, random.Random(1))[obs.seat]


def mean_se(xs):
    m = sum(xs) / len(xs)
    v = sum((x - m) ** 2 for x in xs) / max(1, len(xs) - 1)
    return m, math.sqrt(v / len(xs))


def classify(spot, ref):
    """Frozen cause rule (experiments/disagree_prereg.md). Uses only the decision point and E1-A's
    own re-runs (no hidden cards, no outcomes)."""
    obs, a, b = spot["obs"], spot["e1a"], spot["refs"][ref]
    if obs.street == 0:
        return "preflop"
    if a.kind == RAISE and b.kind == RAISE:
        return "sizing"
    if not same(spot["prior"], a, obs):
        return "opponent_model"
    if not same(spot["noise"], a, obs):
        return "equity_noise"
    if not same(spot["wide"], a, obs):
        return "range_narrowing"
    if obs.street < 3 and spot["why"].get("spr", 0) >= 1.5:
        return "multi_street"
    return "single_street"


def work(args):
    table, seed, start, stop, K = args[:5]
    actor, refs = (args[5], args[6]) if len(args) > 5 else ("mathematical", REFS)
    from poker.strategy.equity import preflop_percentile_table
    preflop_percentile_table()
    lineup = [actor] + TABLES[table]
    n = len(lineup)
    agents = [make(name, seed * 7919 + i * 104729 + start) for i, name in enumerate(lineup)]
    ref_makers = {r: (lambda s=s: make(s, 1)) for r, s in refs.items() if s != "nodelta"}
    shadow = Shadow(agents[0], {r: (ref_makers[r]() if r in ref_makers else "nodelta") for r in refs})
    names = [f"P{i + 1}" for i in range(n)]
    rows, n_dec = [], 0
    for k in range(start, stop):
        deck = deck_for(seed, k)
        for i, ag in enumerate(agents):
            ag.rng.seed(seed * 1_000_003 + k * 31 + i)
        for r in shadow.refs.values():
            if r != "nodelta":
                r.rng.seed(seed * 1_000_003 + k * 31 + 99)
        for ri, rot in enumerate(rotations(n)):
            snap = copy.deepcopy([agents[a] for a in rot])
            seated = [shadow if a == 0 else agents[a] for a in rot]
            seat = rot.index(0)
            shadow.spots = []
            rec = play_hand(seated, deck, stack=STACK, sb=SB, bb=BB, allin_samples=300,
                            rng=random.Random(seed ^ k ^ ri), players=[names[a] for a in rot])
            n_dec += shadow.k
            for si, spot in enumerate(shadow.spots):
                obs = spot["obs"]
                salt = (seed * 1_000_003 + k) * 64 + ri * 8 + si
                cands = {"e1a|e1a": (spot["e1a"], "e1a")}
                for ref in spot["dis"]:
                    b = spot["refs"][ref]
                    cands[f"{ref}|e1a"] = (b, "e1a")
                    if ref in ref_makers:
                        cands[f"{ref}|{ref}"] = (b, ref)
                ev = score(snap, seat, spot, deck, cands, K, salt, ref_makers)
                eq_t = true_equity(deck, obs, n) if obs.street > 0 else None
                base = ev["e1a|e1a"]
                per_ref = {}
                for ref in spot["dis"]:
                    d_e = mean_se([x - y for x, y in zip(ev[f"{ref}|e1a"], base)])
                    d_o = mean_se([x - y for x, y in zip(ev[f"{ref}|{ref}"], base)]) if ref in ref_makers else d_e
                    per_ref[ref] = {"action": astr(spot["refs"][ref]), "cat": classify(spot, ref),
                                    "d_e1a_cont": d_e, "d_own_cont": d_o}
                rows.append({
                    "table": table, "seed": seed, "deck": k, "rot": ri, "k": spot["k"],
                    "street": obs.street, "seat": seat, "pos": round(obs.position(), 2), "hole": obs.hole,
                    "board": obs.board, "pot": obs.pot, "to_call": obs.to_call, "stack": obs.my_stack,
                    "stacks": obs.stacks, "active": obs.active, "n_live": sum(obs.active),
                    "history": [[e.street, e.seat, e.kind, e.amount] for e in obs.history],
                    "players": obs.players, "e1a": astr(spot["e1a"]), "e1a_prior_model": astr(spot["prior"]),
                    "e1a_reseeded": astr(spot["noise"]), "e1a_no_narrowing": astr(spot["wide"]),
                    "e1a_why": spot["why"], "refs": {r: astr(a) for r, a in spot["refs"].items()},
                    "eq_true": eq_t, "ev_e1a": mean_se(base), "per_ref": per_ref,
                })
            assert rec.payoffs is not None
    return {"table": table, "seed": seed, "start": start, "decisions": n_dec, "rows": rows}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", required=True)
    ap.add_argument("--decks", type=int, default=60)
    ap.add_argument("--K", type=int, default=16)
    ap.add_argument("--chunk", type=int, default=5)
    ap.add_argument("--tables", nargs="+", default=ORIGINAL_TABLES)
    ap.add_argument("--actor", default="mathematical")
    ap.add_argument("--refs", nargs="+", default=None, help="name=spec pairs (default SHARINGAN + Fullhouse)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    from experience.seeds import purpose_of_seed
    for s in a.seeds:
        assert purpose_of_seed(s) in ("monitor", "confirm"), (s, purpose_of_seed(s))
    refs = dict(x.split("=", 1) for x in a.refs) if a.refs else REFS
    assert "e1a" not in refs, "'e1a' is the actor's key in the score table; name the reference otherwise"
    jobs = [(t, s, st, min(a.decks, st + a.chunk), a.K, a.actor, refs) for s in a.seeds for t in a.tables
            for st in range(0, a.decks, a.chunk)]
    t0 = time.time()
    done = 0
    with gzip.open(a.out, "wt") as f, Pool(a.workers) as pool:
        for res in pool.imap_unordered(work, jobs):
            done += 1
            f.write(json.dumps({"job": [res["table"], res["seed"], res["start"]], "decisions": res["decisions"]}) + "\n")
            for r in res["rows"]:
                f.write(json.dumps(r) + "\n")
            f.flush()
            print(f"{done}/{len(jobs)} {res['table']} s{res['seed']} @{res['start']} dec={res['decisions']} "
                  f"spots={len(res['rows'])} {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
