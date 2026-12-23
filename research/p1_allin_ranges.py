"""P1 step 1: opponent-conditioned post-flop shove ranges for L1.1, tested as a RANGE correction only.

L1.1 gives a player who shoves post-flop the same range it gives any post-flop raiser: its pre-flop width times a
board "keep" (the top `keep` share of hands on this board), keep = 1 - narrow*(1 - prod(0.3..0.8 per raise,
0.75 per call)). P0 and PR 27 found the resulting equity too high against shovers (stated 0.45, true 0.34).

This script changes nothing in L1.1. It
  collect  plays SNGs with L1.1 and, at every post-flop decision of L1.1 that faces an all-in, records the public
           context, L1.1's own widths/keeps, the shover's position in that list, and (for scoring/fitting only)
           everyone's actual hole cards. For each it precomputes the modelled equity with the shover's keep
           multiplied by each m in GRID (same widths, `--samples` draws) and the true equity vs actual holdings.
  fit      per context cell, the keep multiplier whose mean modelled equity matches the mean true equity (cells
           backed off to coarser cells when thin). Cells use public information only: street, how the shove came
           (bet into nobody / raise over a bet / check-raise), the shover's observed aggression in L1.1's own public
           opponent model (low < 0.40 <= mid < 0.55 <= high), shove size vs pot, stage.
  eval     on another seed: mean modelled-minus-true equity, absolute error and binned calibration, L1.1's keep vs
           corrected keep, by cell / field / opponent; no decision changes.

    python research/p1_allin_ranges.py collect --seed 101 --blocks 20 --out /tmp/p1/c101.jsonl.gz
    python research/p1_allin_ranges.py fit /tmp/p1/c101.jsonl.gz ... --out results/p1/table.json
    python research/p1_allin_ranges.py eval /tmp/p1/c103.jsonl.gz --table results/p1/table.json --out results/p1/eval_103.json
"""
from __future__ import annotations

import argparse
import gzip
import json
import multiprocessing as mp
import os
import random
import sys
import time
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sng.engine as engine  # noqa: E402
from poker.strategy.equity import preflop_percentile_table, showdown_equity  # noqa: E402
from poker.strategy.ranges import equity_vs_ranges  # noqa: E402
from research.p0_loss_map import HERO, POPULATIONS  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402

GRID = [1.0, 0.8, 0.65, 0.5, 0.4, 0.3, 0.22, 0.15, 0.1, 0.06]
_ORIG = engine.play_hand


def shover_of(obs):
    """Seat of the player whose all-in L1.1 faces post-flop, or None."""
    if obs.street < 1 or obs.to_call <= 0:
        return None
    ev = obs.street_events()
    raises = [e for e in ev if e.kind == "r"]
    if not raises:
        return None
    v = raises[-1].seat
    if v == obs.seat or obs.stacks[v] != 0 or not obs.active[v]:
        return None
    return v


def features(obs, v) -> dict:
    ev = obs.street_events()
    i_last = max(i for i, e in enumerate(ev) if e.kind == "r")
    before = ev[:i_last]
    prior_raise = any(e.kind == "r" for e in before)
    v_checked = any(e.seat == v and e.kind == "c" and e.to_call == 0 for e in before)
    how = "raise" if prior_raise else ("checkraise" if v_checked else "bet")
    if prior_raise and v_checked:
        how = "checkraise"
    last = ev[i_last]
    shove_amt = last.amount  # raise-to on this street
    size = shove_amt / max(1, last.pot_before)
    pre_aggr = [e.seat for e in obs.history if e.street == 0 and e.kind == "r"][-1:] == [v]
    n_live = sum(obs.active)
    t = obs.tournament or {}
    left = t.get("left", obs.n_players)
    paid = sum(1 for p in t.get("prizes", [1, 1, 1]) if p > 0)
    stage = "hu" if left == 2 else "late" if left <= paid + 1 else "early"
    # hero position relative to the shover post-flop
    hero_ip = obs.position() > obs.position(v)
    return {"street": obs.street, "how": how, "size": "small" if size <= 0.75 else "pot" if size <= 1.5 else "over",
            "stage": stage, "ip": hero_ip, "pre_aggr": pre_aggr, "multi": n_live > 2,
            "shove_bb": round(shove_amt / obs.bb, 2), "pot_bb": round(obs.pot / obs.bb, 2)}


class Tap:
    def __init__(self, inner):
        self.__dict__.update(inner=inner, cur=[])

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def __setattr__(self, k, v):
        setattr(self.inner, k, v)

    def new_hand(self, seat, n):
        self.__dict__["cur"] = []
        self.inner.new_hand(seat, n)

    def end_hand(self, res):
        self.inner.end_hand(res)

    def act(self, obs):
        v = shover_of(obs)
        pre = None
        if v is not None:
            widths, keeps = self.inner._ranges(obs)  # L1.1's own range model (read only; consumes no rng)
            opp = [s for s in range(obs.n_players) if s != obs.seat and obs.active[s]]
            ps = self.inner.model.get(obs.players[v])  # L1.1's public stats on the shover
            stats = {"agg_est": round(ps.est("agg"), 3), "vpip_est": round(ps.est("vpip"), 3),
                     "agg_conf": round(ps.confidence("agg"), 3)}
            pre = (obs, v, widths, keeps, opp.index(v), stats)
        a = self.inner.act(obs)
        if pre:
            w = self.inner.explain() if hasattr(self.inner, "explain") else {}
            self.cur.append(pre + (a, w if isinstance(w, dict) else {}))
        return a


class Ctx:
    key = None
    lineup = None
    pop = None
    rows = None
    samples = 600
    ents = None


def _hook(agents, deck, **kw):
    rec = _ORIG(agents, deck, **kw)
    hero = next((i for i, a in enumerate(agents) if isinstance(a, Tap)), None)
    if hero is None:
        return rec
    tap = agents[hero]
    h = (kw.get("context") or {}).get("hand_no", -1)
    for d, (obs, v, widths, keeps, iv, stats, act, why) in enumerate(tap.cur):
        rng = random.Random(derive("p1-eq/1", *Ctx.key, h, d))
        holes = [rec.hole[i] if obs.active[i] else None for i in range(len(agents))]
        c = showdown_equity(holes, obs.board, 3000, rng)[hero]
        bs = []
        for m in GRID:
            k = list(keeps)
            k[iv] = max(0.02, k[iv] * m)
            bs.append(round(equity_vs_ranges(obs.hole, obs.board, widths, Ctx.samples, rng, k), 4))
        kw_ = list(keeps)
        kw_[iv] = 1.0  # shover's whole pre-flop range, no board narrowing: the bluff/draw component
        b_wide = round(equity_vs_ranges(obs.hole, obs.board, widths, Ctx.samples, rng, kw_), 4)
        f = features(obs, v)
        row = {"seed": Ctx.key[0], "t": Ctx.key[1], "rotation": Ctx.key[2], "pop": Ctx.pop, "h": h, "d": d,
               "shover": Ctx.lineup[Ctx.ents[v]], "width": round(widths[iv], 4), "keep": round(keeps[iv], 4),
               "req": why.get("req"), "eq_stated": why.get("eq"), "action": act.kind, "c": round(c, 4), "b": bs, "b_wide": b_wide,
               **f, **stats, "agg": "low" if stats["agg_est"] < 0.40 else "mid" if stats["agg_est"] < 0.55 else "high"}
        Ctx.rows.append(row)
    return rec


def _job(args):
    pop, seed, t, samples = args
    preflop_percentile_table()
    cfg = PRESETS["standard"]
    lineup = [HERO] + POPULATIONS[pop]
    rows = []
    t0 = time.time()
    for r in range(cfg.entrants):
        agents = [make(spec, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, spec in enumerate(lineup)]
        agents[0] = Tap(agents[0])
        ids = {id(a): e for e, a in enumerate(agents)}
        Ctx.key, Ctx.lineup, Ctx.pop, Ctx.rows, Ctx.samples = (seed, t, r), lineup, pop, [], samples

        def hook(hand_agents, deck, **kw):
            Ctx.ents = [ids[id(a)] for a in hand_agents]
            return _hook(hand_agents, deck, **kw)

        engine.play_hand = hook
        try:
            engine.play_tournament(agents, seating_for(r, cfg.entrants), cfg, seed, t, r)
        finally:
            engine.play_hand = _ORIG
        rows += Ctx.rows
    return pop, t, rows, time.time() - t0


def cmd_collect(a):
    check_seed(a.seed, allow_confirm=a.confirm)
    pops = a.pops.split(",") if a.pops else list(POPULATIONS)
    jobs = [(p, a.seed, t, a.samples) for t in range(a.blocks) for p in pops]
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    t0, n = time.time(), 0
    with gzip.open(a.out, "wt") as fh, mp.get_context("fork").Pool(a.workers) as pool:
        for done, (pop, t, rows, secs) in enumerate(pool.imap_unordered(_job, jobs), 1):
            for row in rows:
                fh.write(json.dumps(row, separators=(",", ":")) + "\n")
            fh.flush()
            n += len(rows)
            if done % 11 == 0 or done == len(jobs):
                print(f"[{done}/{len(jobs)}] rows={n} elapsed={time.time() - t0:.0f}s", flush=True)


def _load(paths):
    rows = []
    for p in paths:
        with gzip.open(p, "rt") as fh:
            rows += [json.loads(x) for x in fh]
    return rows


LEVELS = [("street",), ("street", "how"), ("street", "how", "agg"), ("street", "how", "agg", "size"),
          ("street", "how", "agg", "size", "stage")]


def cell(r, lvl):
    return "|".join(f"{k}={r[k]}" for k in LEVELS[lvl])


BETAS = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]


def pred(r, j, beta):
    return (1 - beta) * r["b"][j] + beta * r["b_wide"]


def best_param(sub, model):
    """(grid index, bluff share) minimising mean squared error of modelled vs true equity in the cell."""
    betas = BETAS if model == "polar" else [0.0]
    best, err = (0, 0.0), 1e9
    for j in range(len(GRID)):
        for be in betas:
            e = sum((pred(r, j, be) - r["c"]) ** 2 for r in sub)
            if e < err:
                best, err = (j, be), e
    return best


def best_m(sub):
    """Grid index whose mean modelled equity is closest to the mean true equity."""
    mc = sum(r["c"] for r in sub) / len(sub)
    errs = [abs(sum(r["b"][j] for r in sub) / len(sub) - mc) for j in range(len(GRID))]
    return min(range(len(GRID)), key=errs.__getitem__)


def cmd_fit(a):
    rows = _load(a.paths)
    table = {"grid": GRID, "levels": [list(x) for x in LEVELS], "min_n": a.min_n, "cells": {}, "n_rows": len(rows),
             "fit_files": a.paths, "model": a.model, "objective": "mse"}
    for lvl in range(len(LEVELS)):
        by = defaultdict(list)
        for r in rows:
            by[cell(r, lvl)].append(r)
        for k, sub in by.items():
            if len(sub) >= a.min_n:
                j, be = best_param(sub, a.model)
                table["cells"][k] = {"m": GRID[j], "beta": be, "n": len(sub)}
    with open(a.out, "w") as fh:
        json.dump(table, fh, indent=1)
    for k, v in sorted(table["cells"].items()):
        print(k, v)


def lookup(table, r):
    """Most specific cell with enough data; returns (grid index, bluff share)."""
    for lvl in range(len(LEVELS) - 1, -1, -1):
        c = table["cells"].get(cell(r, lvl))
        if c:
            return GRID.index(c["m"]), c.get("beta", 0.0)
    return 0, 0.0


def _summ(sub, j_of):
    n = len(sub)
    b0 = [r["b"][0] for r in sub]
    b1 = [pred(r, *j_of(r)) for r in sub]
    c = [r["c"] for r in sub]
    f = lambda xs: round(sum(xs) / n, 4)  # noqa: E731
    return {"n": n, "true": f(c), "l11_model": f(b0), "corrected": f(b1),
            "bias_l11": round(f(b0) - f(c), 4), "bias_corr": round(f(b1) - f(c), 4),
            "abs_l11": f([abs(x - y) for x, y in zip(b0, c)]), "abs_corr": f([abs(x - y) for x, y in zip(b1, c)]),
            "mse_l11": f([(x - y) ** 2 for x, y in zip(b0, c)]), "mse_corr": f([(x - y) ** 2 for x, y in zip(b1, c)])}


def _boot_diff(rows, j_of, reps=1000):
    cl = defaultdict(list)
    for r in rows:
        cl[(r["pop"], r["t"], r["rotation"])].append(r)
    keys = sorted(cl)
    rng = random.Random(9)
    stats = {"bias_corr": [], "abs_gain": [], "mse_gain": []}
    for _ in range(reps):
        s = [r for _ in keys for r in cl[keys[rng.randrange(len(keys))]]]
        m = _summ(s, j_of)
        stats["bias_corr"].append(m["bias_corr"])
        stats["abs_gain"].append(m["abs_corr"] - m["abs_l11"])
        stats["mse_gain"].append(m["mse_corr"] - m["mse_l11"])
    out = {}
    for k, v in stats.items():
        v.sort()
        out[k] = [round(v[int(0.025 * reps)], 4), round(v[int(0.975 * reps) - 1], 4)]
    return out


def cmd_eval(a):
    rows = _load(a.paths)
    table = json.load(open(a.table))
    j_of = lambda r: lookup(table, r)  # noqa: E731
    out = {"rows": len(rows), "table": a.table, "all": _summ(rows, j_of), "ci": _boot_diff(rows, j_of)}
    for key in ("street", "how", "agg", "size", "stage", "ip", "multi", "pre_aggr", "pop", "shover", "action"):
        by = defaultdict(list)
        for r in rows:
            by[str(r[key])].append(r)
        out["by_" + key] = {k: _summ(v, j_of) for k, v in sorted(by.items(), key=lambda kv: -len(kv[1]))}
    # calibration bins by modelled equity
    for name, jf in (("l11", lambda r: (0, 0.0)), ("corrected", j_of)):
        bins = defaultdict(list)
        for r in rows:
            b = pred(r, *jf(r))
            bins[min(9, int(b * 10))].append((b, r["c"]))
        out["calib_" + name] = {f"{k / 10:.1f}": [len(v), round(sum(x for x, _ in v) / len(v), 3),
                                                  round(sum(y for _, y in v) / len(v), 3)] for k, v in sorted(bins.items())}
    # decisions that the corrected range would flip under L1.1's own threshold (eq >= req + margin ~ req)
    flips = [r for r in rows if r.get("req") is not None and r["action"] == "c" and pred(r, *j_of(r)) < r["req"]]
    out["calls_now_below_price"] = {"n": len(flips), "per_row": round(len(flips) / max(1, len(rows)), 3),
                                    "mean_true": round(sum(r["c"] for r in flips) / max(1, len(flips)), 3),
                                    "mean_req": round(sum(r["req"] for r in flips) / max(1, len(flips)), 3)}
    with open(a.out, "w") as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps({k: out[k] for k in ("rows", "all", "ci", "calls_now_below_price")}, indent=1))
    for key in ("street", "how", "stage", "pop"):
        print(key, {k: (v["n"], v["bias_l11"], v["bias_corr"]) for k, v in out["by_" + key].items()})


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--seed", type=int, required=True)
    c.add_argument("--blocks", type=int, default=10)
    c.add_argument("--pops", default="")
    c.add_argument("--samples", type=int, default=600)
    c.add_argument("--workers", type=int, default=4)
    c.add_argument("--out", required=True)
    c.add_argument("--confirm", action="store_true", help="pre-registered confirmation seed only")
    f = sub.add_parser("fit")
    f.add_argument("paths", nargs="+")
    f.add_argument("--min-n", type=int, default=60)
    f.add_argument("--model", choices=["keep", "polar"], default="polar")
    f.add_argument("--out", required=True)
    e = sub.add_parser("eval")
    e.add_argument("paths", nargs="+")
    e.add_argument("--table", required=True)
    e.add_argument("--out", required=True)
    a = ap.parse_args()
    {"collect": cmd_collect, "fit": cmd_fit, "eval": cmd_eval}[a.cmd](a)


if __name__ == "__main__":
    main()
