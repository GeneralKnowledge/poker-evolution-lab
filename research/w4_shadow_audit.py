"""W4 decision-value audit: a shadow harness that compares inference models on IDENTICAL decision states.

Frozen L1.1 plays the tournaments. At every decision where L1.1 faces a post-flop bet, each inference model
(fair2 = exact programs from pre-hand state, pop2 = the field's program mixture, bank = 21-program bank identified
from earlier hands, plus L1.1's own ranges) computes its equity on that same state, and a copy of L1.1 taken just
before the decision chooses its action with that equity (L1.1's rules unchanged, same random state for every model).
Every distinct action chosen, plus fold and call, is then valued by counterfactual rollouts of the rest of the hand:
all agents deep-copied before the hand (so start-of-hand draws match the real hand), actual hole cards kept, the
unseen board redrawn per rollout, common random numbers across actions, L1.1 itself playing its later decisions.
Value = chips and the change in the hero's end-of-hand ICM equity (buy-ins; the payout proxy).

Nothing here changes any agent's play: the shadows only read public records, and true cards are used for SCORING
(rollouts, eq_true) only.

    python research/w4_shadow_audit.py run --seed 387 --fields weak_beginner,weak_lag --tournaments 2 --R 8 --out X.jsonl.gz
    python research/w4_shadow_audit.py report X.jsonl.gz [--out Y.json]
"""
from __future__ import annotations

import argparse
import copy
import gzip
import json
import math
import multiprocessing as mp
import os
import random
import sys
import time
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sng.engine as engine  # noqa: E402
from poker.agents import mathematical  # noqa: E402
from poker.agents import w4_fair  # noqa: E402
from poker.agents.w4_bank import BankOracleAgent, FairOracleV2, HierarchicalOracle, PopulationOracleV2  # noqa: E402
from poker.agents.w4_learned import AdaptiveLearnedOracle, GuardedBroadOracle, LearnedPopOracle  # noqa: E402
from poker.environment.actions import CALL, FOLD, RAISE, Action  # noqa: E402
from poker.strategy.equity import preflop_percentile_table, showdown_equity  # noqa: E402
from research.p0_loss_map import _deck, hand_end_equity  # noqa: E402
from research.w4_fields import ALL_FIELDS  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402

HERO = "e1b_hu_sc"
_ORIG = engine.play_hand
KIND = {"f": FOLD, "c": CALL, "r": RAISE}
MODELS = ("fair2", "pop2", "bank", "hier", "hier_t", "learn", "learn_pool", "learn_u", "ad_broad", "ad200", "ad50", "guard", "guard_m")
TABLE_U = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "poker", "agents", "data", "w4_learned_u0.json")


class Hero:
    """L1.1 plus three shadow belief models. Plays exactly as L1.1."""

    def __init__(self, inner, field, seed, models=("fair2", "pop2", "bank")):
        d = self.__dict__
        build = {"pop2": lambda: PopulationOracleV2(seed + 1, population=field),
                 "bank": lambda: BankOracleAgent(seed + 2),
                 "hier": lambda: HierarchicalOracle(seed + 3, population=field),
                 "hier_t": lambda: HierarchicalOracle(seed + 4, population=field, temper=0.5),
                 "learn": lambda: LearnedPopOracle(seed + 5, population=field),
                 "learn_pool": lambda: LearnedPopOracle(seed + 6, population="pooled"),
                 "learn_u": lambda: LearnedPopOracle(seed + 7, population=field, table=TABLE_U),
                 "ad_broad": lambda: AdaptiveLearnedOracle(seed + 8, session=field, adapt=False),
                 "ad200": lambda: AdaptiveLearnedOracle(seed + 9, session=field, k=200.0),
                 "ad50": lambda: AdaptiveLearnedOracle(seed + 10, session=field, k=50.0),
                 "guard": lambda: GuardedBroadOracle(seed + 11, session=field),
                 "guard_m": lambda: GuardedBroadOracle(seed + 12, session=field, margin=0.05, min_actions=30)}
        fair = FairOracleV2(seed)  # always built: it records the public actions every shadow model reads
        d.update(inner=inner, fair=fair, dec=[], secs=defaultdict(float),
                 shadows={m: fair if m == "fair2" else build[m]() for m in models})

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def __setattr__(self, k, v):
        setattr(self.inner, k, v)

    def new_hand(self, seat, n):
        self.inner.new_hand(seat, n)
        f = self.fair
        f.new_hand(seat, n)  # installs the public-action recorders on the opponents, takes pre-hand copies
        for m, o in self.shadows.items():
            if o is not f:
                o._seat, o._n_players, o.snap, o._cache, o._my_hole, o.rec = seat, n, {}, {}, None, f.rec
        self.__dict__["dec"] = []

    def end_hand(self, res):
        self.inner.end_hand(res)
        for m, o in self.shadows.items():
            if hasattr(o, "observe"):
                t0 = time.time()
                o.observe(res, self.fair.rec, self.__dict__.get("my_hole"))
                self.secs[m + "_learn"] += time.time() - t0
        t0 = time.time()
        for m, o in self.shadows.items():
            if isinstance(o, BankOracleAgent) and not isinstance(o, PopulationOracleV2):
                t0 = time.time()
                o.rec = self.fair.rec
                o.end_hand(res)  # identity update from this hand's public actions and shown cards
                self.secs[m + "_ident"] += time.time() - t0

    def act(self, obs):
        self.__dict__["my_hole"] = list(obs.hole)
        for o in self.shadows.values():
            if o is not self.fair and o._my_hole is None:
                o._my_hole = list(obs.hole)
        if not (obs.street > 0 and obs.to_call > 0):
            return self.inner.act(obs)
        base = copy.deepcopy(self.inner)
        a = self.inner.act(obs)
        why = dict(self.inner.explain() or {})
        eqs = {}
        for name, o in self.shadows.items():
            t0 = time.time()
            o._cache = {}
            eqs[name] = o._posterior_equity(obs)[0]
            self.secs[name] += time.time() - t0
        acts = {"L1.1": a}
        orig = mathematical.equity_vs_ranges
        fb = {}
        for name, eq in eqs.items():
            if getattr(self.shadows[name], "fallback", False):  # readability guard: L1.1 keeps its own ranges
                acts[name] = a
                fb[name] = 1
                continue
            c = copy.deepcopy(base)
            mathematical.equity_vs_ranges = lambda *x, _e=eq, **k: _e
            try:
                acts[name] = c.act(obs)
            finally:
                mathematical.equity_vs_ranges = orig
        holes = w4_fair._frame_local("holes")
        live = [holes[s] if (s == obs.seat or obs.active[s]) else None for s in range(obs.n_players)]
        eq_true = showdown_equity(live, list(obs.board), 400, random.Random(len(obs.history)))[obs.seat]
        ident = {}
        idm = next((o for o in self.shadows.values() if isinstance(o, BankOracleAgent)
                    and not isinstance(o, PopulationOracleV2)), None)
        for s in range(obs.n_players):
            if idm is not None and s != obs.seat and obs.active[s]:
                p = idm._post(obs.players[s])
                k = max(range(len(p)), key=p.__getitem__)
                ident[obs.players[s]] = (idm.bank[k][0], round(p[k], 3))
        self.dec.append({"obs": obs, "k": len(obs.history), "acts": acts, "eqs": eqs, "eq_l11": why.get("eq"),
                         "req": why.get("req", why.get("required")), "eq_true": eq_true, "ident": ident, "fb": fb})
        return a


class Rep:
    """Rollout seat: forces the recorded actions before decision k and `force` at k; own policy afterwards.
    Fresh random draws AFTER the hand start, so the opponent keeps the start-of-hand draws of the real hand."""

    def __init__(self, inner, actions, k, force, hero, key):
        self.inner, self.actions, self.k, self.force, self.hero, self.key = inner, actions, k, force, hero, key

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def new_hand(self, seat, n):
        self.inner.new_hand(seat, n)
        w4_fair._reseed(self.inner, random.Random(derive("w4-shadow-rollout/1", *self.key, seat)))

    def end_hand(self, res):
        self.inner.end_hand(res)

    def act(self, obs):
        i = len(obs.history)
        if i > self.k:
            return self.inner.act(obs)
        try:
            self.inner.act(obs)  # keep its per-hand state in step; the answer is overridden
        except Exception:  # noqa: BLE001
            pass
        if i == self.k:
            return self.force
        _, seat, kind, amt = self.actions[i]
        return Action(KIND[kind], amt) if kind == "r" else Action(KIND[kind])


def _name(obs, a):
    k, amt = w4_fair._legal(obs, a)
    return "fold" if k == "f" else ("call" if k == "c" else f"raise_{amt}")


class Ctx:
    key = rows = field = None
    R = 8


def _hooked(agents, deck, **kw):
    hero = next((i for i, a in enumerate(agents) if isinstance(a, Hero)), None)
    if hero is None:
        return _ORIG(agents, deck, **kw)
    H = agents[hero]
    snaps = [copy.deepcopy(a.inner) if isinstance(a, Hero) else H.fair._clean_copy(a) for a in agents]
    rec = _ORIG(agents, deck, **kw)
    if not H.dec:
        return rec
    ctx = kw.get("context") or {}
    h = ctx.get("hand_no", -1)
    actions = [[e.street, e.seat, e.kind, e.amount] for e in rec.history]
    start = kw["stacks"]
    prizes, buy_in = ctx["prizes"], ctx.get("buy_in", 1.0)
    e0 = hand_end_equity(start, start, prizes)[hero]
    n = len(agents)
    for d, dec in enumerate(H.dec):
        obs, k = dec["obs"], dec["k"]
        alts = {"fold": Action(FOLD), "call": Action(CALL)} if obs.can_fold else {"call": Action(CALL)}
        for a in dec["acts"].values():
            alts.setdefault(_name(obs, a), a)
        t0 = time.time()
        vals = {nm: [] for nm in alts}
        for j in range(Ctx.R):
            rdeck = _deck(rec.hole, obs.street, rec.board, rec.burns,
                          random.Random(derive("w4-shadow-runout/1", *Ctx.key, h, d, j)))
            for nm, force in alts.items():
                seats = [Rep(c, actions, k, force, hero, (*Ctx.key, h, d, j))
                         for c in copy.deepcopy(snaps)]
                r2 = _ORIG(seats, list(rdeck), **{**kw, "allin_samples": 0, "rng": random.Random(0)})
                after = [start[i] + r2.payoffs[i] for i in range(n)]
                vals[nm].append((r2.payoffs[hero] / kw["bb"], (hand_end_equity(start, after, prizes)[hero] - e0) / buy_in))
        live = [i for i in range(n) if obs.active[i] and i != hero]
        eff = min(obs.my_stack + obs.my_bet, max(obs.stacks[i] + obs.bets[i] for i in live)) / obs.bb if live else 0
        Ctx.rows.append({
            "seed": Ctx.key[0], "field": Ctx.field, "t": Ctx.key[1], "rot": Ctx.key[2], "h": h, "d": d,
            "street": obs.street, "n_opp": len(live), "left": n, "pot_bb": round(obs.pot / obs.bb, 2),
            "to_call_bb": round(obs.to_call / obs.bb, 2), "price": round(obs.to_call / (obs.pot + obs.to_call), 3),
            "eff_bb": round(eff, 1), "stage": engine.stage_of(n, ctx["total_chips"] / n / obs.bb,
                                                              sum(1 for p in prizes if p > 0)),
            "acts": {m: _name(obs, a) for m, a in dec["acts"].items()},
            "eqs": {m: round(v, 4) for m, v in dec["eqs"].items()}, "eq_l11": dec["eq_l11"], "req": dec["req"],
            "eq_true": round(dec["eq_true"], 4), "ident": dec["ident"], "fb": dec.get("fb", {}),
            "vals": {nm: [[round(c, 3), round(e, 5)] for c, e in v] for nm, v in vals.items()},
            "rollout_secs": round(time.time() - t0, 2),
            "real_bb": round(rec.payoffs[hero] / kw["bb"], 3),
        })
    return rec


def _session(args):
    field, seed, ts, R = args
    out = []
    for t in ts:
        out.append(_job((field, seed, t, R)))
    return out


def _job(args):
    field, seed, t, R = args
    preflop_percentile_table()
    engine.play_hand = _hooked
    cfg = PRESETS["standard"]
    lineup = [HERO] + ALL_FIELDS[field]
    rows, secs = [], defaultdict(float)
    t0 = time.time()
    models = _job.models
    for r in range(cfg.entrants):
        agents = [make(spec, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, spec in enumerate(lineup)]
        agents[0] = Hero(agents[0], field, derive("w4-shadow/1", seed, t, r) % (2**31), models)
        Ctx.key, Ctx.R, Ctx.rows, Ctx.field = (seed, t, r), R, [], field
        engine.play_tournament(agents, seating_for(r, cfg.entrants), cfg, seed, t, r)
        rows += Ctx.rows
        for k, v in agents[0].secs.items():
            secs[k] += v
    secs["rollouts"] = sum(x["rollout_secs"] for x in rows)
    return field, t, rows, time.time() - t0, dict(secs)


def cmd_run(a):
    check_seed(a.seed)
    _job.models = tuple(a.models.split(","))
    if a.session:  # learning models persist across a field's blocks: one job per field, blocks in order
        jobs = [(f, a.seed, list(range(a.tournaments)), a.R) for f in a.fields.split(",")]
        fn = _session
    else:
        jobs = [(f, a.seed, t, a.R) for t in range(a.tournaments) for f in a.fields.split(",")]
        fn = _job
    t0 = time.time()

    def results(pool):
        for res in pool.imap_unordered(fn, jobs):
            yield from (res if a.session else [res])
    with gzip.open(a.out, "wt") as fh, mp.get_context("fork").Pool(a.workers) as pool:
        for done, (f, t, rows, secs, parts) in enumerate(results(pool), 1):
            for row in rows:
                fh.write(json.dumps(row, separators=(",", ":")) + "\n")
            fh.flush()
            print(f"[{done}/{len(jobs)}] {f} block {t}: {len(rows)} decisions {secs:.0f}s "
                  f"{ {k: round(v) for k, v in parts.items()} } elapsed {time.time() - t0:.0f}s", flush=True)


def _q(row, m, idx):
    v = row["vals"][row["acts"][m]]
    return sum(x[idx] for x in v) / len(v)


def _xfit_best(row, idx):
    """Cross-fitted value of the best evaluated action (choose on half the rollouts, score on the other)."""
    vals = row["vals"]
    R = len(next(iter(vals.values())))
    out = []
    for a_, b_ in ((range(0, R, 2), range(1, R, 2)), (range(1, R, 2), range(0, R, 2))):
        best = max(vals, key=lambda n: sum(vals[n][j][idx] for j in a_))
        out.append(sum(vals[best][j][idx] for j in b_) / len(b_))
    return sum(out) / 2


def _ci(xs):
    n = len(xs)
    if n < 2:
        return [round(xs[0], 5) if xs else None, None, None]
    m = sum(xs) / n
    h = 1.96 * math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1) / n)
    return [round(m, 5), round(m - h, 5), round(m + h, 5)]


def _merge(paths):
    """Join runs of the same seed by decision; the second run's rollouts must reproduce the first's (same common
    random numbers), so values computed once are reused, never recomputed."""
    by, mismatch = {}, 0
    for p in paths:
        for x in gzip.open(p, "rt"):
            r = json.loads(x)
            k = (r["field"], r["t"], r["rot"], r["h"], r["d"])
            if k not in by:
                by[k] = r
                continue
            o = by[k]
            if o["acts"]["L1.1"] != r["acts"]["L1.1"]:
                mismatch += 1
            for nm, v in r["vals"].items():
                if nm in o["vals"] and o["vals"][nm] != v:
                    mismatch += 1
                o["vals"].setdefault(nm, v)
            o["acts"].update(r["acts"])
            o["eqs"].update(r["eqs"])
    rows = list(by.values())
    common = set.intersection(*[set(r["acts"]) for r in rows]) if rows else set()
    return [r for r in rows], mismatch, [m for m in MODELS if m in common]


def cmd_report(a):
    rows, mismatch, present = _merge(a.path)
    print("merged rows", len(rows), "cache mismatches", mismatch)
    rows = [r for r in rows if all(m in r["acts"] for m in present)]
    models = ["L1.1", *present]

    def summarise(rs):
        out = {"n": len(rs)}
        for m in models:
            out[m] = {
                "regret_icm": _ci([_xfit_best(r, 1) - _q(r, m, 1) for r in rs]),
                "regret_bb": _ci([_xfit_best(r, 0) - _q(r, m, 0) for r in rs]),
                "eq_err": round(sum(abs((r["eqs"].get(m) if m != "L1.1" else (r["eq_l11"] or 0)) - r["eq_true"])
                                    for r in rs) / max(1, len(rs)), 4),
                "fold": round(sum(r["acts"][m] == "fold" for r in rs) / max(1, len(rs)), 3),
            }
            if m != "L1.1":
                out[m]["gain_vs_l11_icm"] = _ci([_q(r, m, 1) - _q(r, "L1.1", 1) for r in rs])
                out[m]["changed"] = round(sum(r["acts"][m] != r["acts"]["L1.1"] for r in rs) / max(1, len(rs)), 3)
        for x, y in (("pop2", "fair2"), ("bank", "pop2"), ("hier", "pop2"), ("hier_t", "pop2"), ("hier", "bank"),
                     ("learn", "pop2"), ("learn_pool", "pop2"), ("learn_pool", "learn"), ("learn_pool", "learn_u"),
                     ("learn_u", "pop2"), ("ad_broad", "L1.1"), ("ad200", "ad_broad"), ("ad50", "ad_broad"),
                     ("ad200", "learn_u"), ("ad200", "learn_pool"), ("guard", "ad_broad"), ("guard", "L1.1")):
            if x in present and y in present:
                out[f"{x}_minus_{y}_icm"] = _ci([_q(r, x, 1) - _q(r, y, 1) for r in rs])
        return out

    groups = {
        "all": lambda r: True,
        "field": lambda r: r["field"],
        "early_hands_1_20": lambda r: r["h"] < 20,
        "street": lambda r: ["", "flop", "turn", "river"][r["street"]],
        "pot": lambda r: "pot<10bb" if r["pot_bb"] < 10 else ("pot 10-30bb" if r["pot_bb"] < 30 else "pot>=30bb"),
        "eff": lambda r: "eff<15bb" if r["eff_bb"] < 15 else ("eff 15-40bb" if r["eff_bb"] < 40 else "eff>=40bb"),
        "price": lambda r: "price<0.25" if r["price"] < 0.25 else ("price 0.25-0.4" if r["price"] < 0.4 else "price>=0.4"),
        "stage": lambda r: r["stage"],
        "any_changed": lambda r: any(r["acts"][m] != r["acts"]["L1.1"] for m in present),
    }
    folds = [r for r in rows if r["acts"]["L1.1"] == "fold" and "real_bb" in r]
    bad = [r for r in folds if any(abs(c - r["real_bb"]) > 1e-6 for c, _ in r["vals"]["fold"])]
    rep = {"validity": {"l11_fold_rows": len(folds), "fold_rollouts_not_matching_real_hand": len(bad),
                        "cache_mismatches": mismatch}}
    print("validity:", rep["validity"])
    for g, f in groups.items():
        buckets = defaultdict(list)
        for r in rows:
            buckets[str(f(r))].append(r)
        rep[g] = {k: summarise(v) for k, v in sorted(buckets.items())}
    if a.out:
        json.dump(rep, open(a.out, "w"), indent=1)
    for g in rep:
        if g == "validity":
            continue
        for k, s in rep[g].items():
            print(f"{g:16s} {k:14s} n={s['n']:4d} " + " ".join(
                f"{m}:{s[m]['regret_icm'][0]:+.4f}" for m in models) + "  " + " ".join(
                f"{d[:-4]} {v[0]:+.4f}" for d, v in s.items() if d.endswith("_icm") and v[0] is not None))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--seed", type=int, required=True)
    r.add_argument("--fields", required=True)
    r.add_argument("--tournaments", type=int, default=1, help="blocks of 6 rotations per field")
    r.add_argument("--R", type=int, default=8)
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--models", default="fair2,pop2,bank")
    r.add_argument("--session", action="store_true", help="one job per field with its blocks in order (adaptive models learn across them)")
    r.add_argument("--out", required=True)
    p = sub.add_parser("report")
    p.add_argument("path", nargs="+")
    p.add_argument("--out")
    a = ap.parse_args()
    cmd_run(a) if a.cmd == "run" else cmd_report(a)


if __name__ == "__main__":
    main()
