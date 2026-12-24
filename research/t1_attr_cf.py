"""T1 vs L1.1 attribution, counterfactual part: exact replay of the instrument B tournaments (seed 9921) with
counterfactual rollouts at chosen L1.1 decisions. Diagnostic only.

Each tournament of the pair (lineup [L1.1, T1, L1.1, T1, L1.1, T1], same agent seeds and seating as the
benchmark) is replayed exactly; the replay's digest must equal the stored history's, so the decisions analysed
are the benchmark's own. At the selected L1.1 decisions every alternative is played out from that point with
research/p0_loss_map.rollout_values: everyone's actual hole cards, the board already dealt, the rest redrawn per
rollout, the same runouts and agent seeds for every alternative (common random numbers), every later action by
the agents' own policies. Value = chips won in the hand (bb) and the change in the hero's prize equity at the
end of the hand (buy-ins; ICM for survivors, places for busted players). Not observed outcomes.

Selected decisions:
  hu_button   heads-up against T1, L1.1 on the button, first to act preflop (alternatives fold, limp,
              min-raise, 2.5x/3.5x opens, all in)
  facing_t1   L1.1 facing an all-in by a T1 player, any number of players left (fold vs call)
  first_in    L1.1 first to enter the pot preflop, 3+ players left, effective stack <= 20 bb, a T1 player
              still to act (sampled at --first-rate; alternatives fold, limp, open sizes, all in)

    python research/t1_attr_cf.py run --opp T1-icm --R 16 --out results/t1attr/cf_icm.jsonl.gz
    python research/t1_attr_cf.py report results/t1attr/cf_icm.jsonl.gz --out results/t1attr/cf_icm.json
"""
from __future__ import annotations

import argparse
import copy
import gzip
import json
import multiprocessing as mp
import os
import random
import sys
import time
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402

import sng.engine as engine  # noqa: E402
from poker.environment.actions import FOLD, RAISE  # noqa: E402
from poker.strategy.equity import preflop_percentile_table  # noqa: E402
from research import p0_loss_map as p0  # noqa: E402
from research.t1_attr import L11, OPP, hist_path  # noqa: E402
from sng.config import SNGConfig  # noqa: E402
from sng.engine import depth_band, derive  # noqa: E402
from sng.runner import seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402

SEED = 9921
_ORIG = engine.play_hand


class S:  # per-process state
    lineup = None
    key = None
    rows = None
    R = 16
    ents = None
    hu_rate = 1.0
    face_rate = 1.0
    first_rate = 0.0


def _hook(agents, deck, **kw):
    ctx = kw.get("context") or {}
    h = ctx.get("hand_no", -1)
    taps = [i for i, a in enumerate(agents) if isinstance(a, p0.Tap)]
    snaps = [copy.deepcopy(a.inner if isinstance(a, p0.Tap) else a) for a in agents]
    rec = _ORIG(agents, deck, **kw)
    n = len(agents)
    ents = S.ents
    team = [S.lineup[ents[i]] == L11 for i in range(n)]  # True = L1.1
    actions = [[e.street, e.seat, e.kind, e.amount] for e in rec.history]
    hand_kw = dict(kw)
    for hero in taps:
        for d, (obs, act, why) in enumerate(agents[hero].cur):
            k = len(obs.history)
            last_r = next((e for e in reversed(obs.history) if e.kind == "r"), None)
            facing_t1_allin = (obs.to_call > 0 and last_r is not None and not team[last_r.seat]
                               and obs.stacks[last_r.seat] == 0)
            hu_btn = (n == 2 and not all(team) and hero == 1 and obs.street == 0
                      and not any(e.seat == hero for e in obs.history))
            first_in = (n > 2 and obs.street == 0 and not any(e.kind in ("r", "c") for e in obs.history)
                        and S.first_rate > 0)
            if hu_btn:
                kind, rate = "hu_button", S.hu_rate
            elif facing_t1_allin:
                kind, rate = "facing_t1", S.face_rate
            elif first_in:
                live_ = [i for i in range(n) if obs.active[i] and i != hero]
                eff_ = min(obs.my_stack + obs.my_bet, max(obs.stacks[i] + obs.bets[i] for i in live_)) / obs.bb
                if eff_ > 20 or all(team[i] for i in live_):
                    continue
                kind, rate = "first_in", S.first_rate
            else:
                continue
            dkey = (*S.key, h, hero, d)
            if random.Random(derive("t1attr-sel/1", *dkey)).random() >= rate:
                continue
            alts, chosen = p0.alternatives(obs, act)
            if kind == "facing_t1":
                alts = {nm: a for nm, a in alts.items() if nm in ("fold", "call")}
                chosen = "fold" if act.kind == FOLD else "call"
            if len(alts) < 2:
                continue
            t0 = time.time()
            vals = p0.rollout_values(snaps, hero, actions, k, alts, hand_kw, rec.hole, obs.street, rec.board,
                                     rec.burns, S.R, dkey, (ctx["prizes"], ctx["entrants"], ctx.get("buy_in", 1.0)))
            live = [i for i in range(n) if obs.active[i] and i != hero]
            eff = min(obs.my_stack + obs.my_bet, max(obs.stacks[i] + obs.bets[i] for i in live)) / obs.bb
            hole = obs.hole
            S.rows.append({
                "t": S.key[1], "rotation": S.key[2], "h": h, "hero": hero, "d": d, "kind": kind, "left": n,
                "band": depth_band(eff), "eff_bb": round(eff, 2),
                "pos": "BB" if (n == 2 and hero == 0) or (n > 2 and hero == 1) else "SB" if n > 2 and hero == 0
                else "BTN" if hero == n - 1 else "other",
                "hole": hole, "pct": round(preflop_percentile_table()[_cls(hole)], 3),
                "chosen": chosen, "chosen_amt": int(act.amount) if act.kind == RAISE else None,
                "vals": {nm: [[round(c, 3), round(e, 5)] for c, e in vs] for nm, vs in vals.items()},
                "actual_bb": round(rec.payoffs[hero] / obs.bb, 3), "secs": round(time.time() - t0, 2),
            })
    return rec


def _cls(hole):
    from poker.strategy.equity import hand_class
    return hand_class(hole)


def _job(args):
    opp, t, R, hu_rate, face_rate, first_rate = args
    preflop_percentile_table()
    engine.play_hand = _hook
    cfg = SNGConfig.from_dict(S.cfg_d)
    lineup = [L11, OPP[opp]] * 3
    S.lineup, S.R, S.hu_rate, S.face_rate, S.first_rate = lineup, R, hu_rate, face_rate, first_rate
    rows, digests = [], []
    t0 = time.time()
    for r in range(cfg.entrants):
        agents = [make(spec, derive("sng-agent/1", SEED, t, r, e) % (2**31)) for e, spec in enumerate(lineup)]
        for e in range(0, 6, 2):
            agents[e] = p0.Tap(agents[e])
        ids = {id(a): e for e, a in enumerate(agents)}
        S.key, S.rows = (SEED, t, r), []

        def hook(hand_agents, deck, **kw):
            S.ents = [ids[id(a)] for a in hand_agents]
            return _hook(hand_agents, deck, **kw)

        engine.play_hand = hook
        hist = engine.play_tournament(agents, seating_for(r, cfg.entrants), cfg, SEED, t, r)
        engine.play_hand = _hook
        digests.append((t, r, hist["digest"]))
        rows += S.rows
    return t, rows, digests, time.time() - t0


def cmd_run(a):
    stored = {}
    cfg_d = None
    for line in gzip.open(hist_path(a.hist, a.opp), "rt"):
        T = json.loads(line)
        stored[(T["t"], T["rotation"])] = T["digest"]
        cfg_d = T["config"]
    S.cfg_d = cfg_d
    blocks = sorted({t for t, _ in stored})
    if a.blocks:
        blocks = blocks[:a.blocks]
    jobs = [(a.opp, t, a.R, a.hu_rate, a.face_rate, a.first_rate) for t in blocks]
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    t0, n, bad = time.time(), 0, 0
    with gzip.open(a.out, "wt") as fh, mp.get_context("fork").Pool(a.workers) as pool:
        for done, (t, rows, digests, secs) in enumerate(pool.imap_unordered(_job, jobs), 1):
            for tt, r, dg in digests:
                if stored[(tt, r)] != dg:
                    bad += 1
            for row in rows:
                fh.write(json.dumps(row, separators=(",", ":")) + "\n")
            fh.flush()
            n += len(rows)
            print(f"[{done}/{len(jobs)}] t={t} rows={len(rows)} {secs:.0f}s total={n} digest_mismatch={bad} "
                  f"elapsed={time.time() - t0:.0f}s", flush=True)
    if bad:
        raise SystemExit(f"{bad} replays differ from the stored histories")


def _mean(vs, c):
    return float(np.mean([v[c] for v in vs]))


def cmd_report(a):
    rows = [json.loads(x) for p in a.paths for x in gzip.open(p, "rt")]
    blocks = sorted({r["t"] for r in rows})
    rng = np.random.default_rng(7)
    idx = rng.integers(0, len(blocks), size=(2000, len(blocks)))
    nT = 6 * len(blocks)  # tournaments analysed (selection rate 1)

    def ci_by_block(per_row, keyf):
        """Sum per group per block of per_row(row) -> mean per tournament with a block bootstrap."""
        out = {}
        groups = defaultdict(lambda: defaultdict(float))
        cnt = defaultdict(int)
        for r in rows:
            for g in keyf(r):
                groups[g][r["t"]] += per_row(r)
                cnt[g] += 1
        for g, by in groups.items():
            x = np.array([by.get(b, 0.0) for b in blocks]) / 6
            bs = x[idx].mean(1)
            out[g] = {"n": cnt[g], "per_tournament": float(x.mean()),
                      "ci": [float(np.quantile(bs, .025)), float(np.quantile(bs, .975))]}
        return out

    def best_alt(r, c):
        return max(r["vals"], key=lambda nm: _mean(r["vals"][nm], c))

    rep = {"blocks": len(blocks), "rows": len(rows)}
    # 1. hu_button: what L1.1 does, and the value of each alternative against the chosen action
    hb = [r for r in rows if r["kind"] == "hu_button"]
    alt_names = sorted({nm for r in hb for nm in r["vals"]})
    tab = {}
    for band in sorted({r["band"] for r in hb}) + ["all"]:
        sub = [r for r in hb if band in ("all", r["band"])]
        e = {"n": len(sub), "chosen": dict(sorted(_count(r["chosen"] for r in sub).items()))}
        for nm in alt_names:
            have = [r for r in sub if nm in r["vals"]]
            if not have:
                continue
            dch = [_mean(r["vals"][nm], 0) - _mean(r["vals"][r["chosen"]], 0) for r in have]
            dic = [_mean(r["vals"][nm], 1) - _mean(r["vals"][r["chosen"]], 1) for r in have]
            e[f"{nm} - chosen"] = {"chips_bb": float(np.mean(dch)), "icm": float(np.mean(dic)), "n": len(have)}
        tab[band] = e
    rep["hu_button"] = tab
    # policy-change totals per tournament (per seat units as B: divide by 3 L1.1 seats and halve for the
    # antisymmetric per-seat payout scale is not applied: these are L1.1's own gains per tournament)
    for nm in ("allin", "fold", "check", "call", "r_min"):
        rep[f"hu_button switch all to {nm}"] = ci_by_block(
            lambda r, nm=nm: (_mean(r["vals"][nm], 1) - _mean(r["vals"][r["chosen"]], 1)) if nm in r["vals"] else 0.0,
            lambda r: [f"{r['band']}", "all"] if r["kind"] == "hu_button" else [])
        rep[f"hu_button switch all to {nm} (chips)"] = ci_by_block(
            lambda r, nm=nm: (_mean(r["vals"][nm], 0) - _mean(r["vals"][r["chosen"]], 0)) if nm in r["vals"] else 0.0,
            lambda r: [f"{r['band']}", "all"] if r["kind"] == "hu_button" else [])
    # 2. facing T1 all-in: call vs fold, by players left and band; L1.1's choice and the oracle-free regret
    fr = [r for r in rows if r["kind"] == "facing_t1"]
    face = {}
    for g in sorted({(r["left"], r["band"]) for r in fr}):
        sub = [r for r in fr if (r["left"], r["band"]) == g]
        d_icm = [_mean(r["vals"]["call"], 1) - _mean(r["vals"]["fold"], 1) for r in sub]
        d_ch = [_mean(r["vals"]["call"], 0) - _mean(r["vals"]["fold"], 0) for r in sub]
        calls = [r["chosen"] == "call" for r in sub]
        face[f"{g[0]} left {g[1]}"] = {
            "n": len(sub), "l11_call_share": float(np.mean(calls)),
            "call_better_icm_share": float(np.mean([x > 0 for x in d_icm])),
            "call_better_chips_share": float(np.mean([x > 0 for x in d_ch])),
            "mean_call_minus_fold_icm": float(np.mean(d_icm)), "mean_call_minus_fold_bb": float(np.mean(d_ch)),
        }
    rep["facing_t1"] = face
    # value L1.1 would gain per tournament by following the rollout-best action (in-sample: an upper bound,
    # uses the actual cards; reported only to size the area, never as a policy)
    rep["facing_t1 hindsight ceiling icm"] = ci_by_block(
        lambda r: max(_mean(v, 1) for v in r["vals"].values()) - _mean(r["vals"][r["chosen"]], 1),
        lambda r: [f"{r['left']} left", "all"] if r["kind"] == "facing_t1" else [])
    rep["facing_t1 switch all to call icm"] = ci_by_block(
        lambda r: _mean(r["vals"]["call"], 1) - _mean(r["vals"][r["chosen"]], 1),
        lambda r: [f"{r['left']} left", "all"] if r["kind"] == "facing_t1" else [])
    rep["facing_t1 switch all to fold icm"] = ci_by_block(
        lambda r: _mean(r["vals"]["fold"], 1) - _mean(r["vals"][r["chosen"]], 1),
        lambda r: [f"{r['left']} left", "all"] if r["kind"] == "facing_t1" else [])
    json.dump(rep, open(a.out, "w"), indent=1)
    print(json.dumps(rep, indent=1)[:6000])


def _count(it):
    c = defaultdict(int)
    for x in it:
        c[x] += 1
    return c


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--opp", default="T1-icm", choices=list(OPP))
    r.add_argument("--hist", default="/home/user/xplay/b9921")
    r.add_argument("--blocks", type=int, default=0, help="first N blocks only (0 = all 60)")
    r.add_argument("--R", type=int, default=16)
    r.add_argument("--hu-rate", type=float, default=1.0)
    r.add_argument("--face-rate", type=float, default=1.0)
    r.add_argument("--first-rate", type=float, default=0.0, help="share of L1.1 first-in spots (3+ left, <=20 bb)")
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--out", required=True)
    p = sub.add_parser("report")
    p.add_argument("paths", nargs="+")
    p.add_argument("--out", required=True)
    a = ap.parse_args()
    cmd_run(a) if a.cmd == "run" else cmd_report(a)


if __name__ == "__main__":
    main()
