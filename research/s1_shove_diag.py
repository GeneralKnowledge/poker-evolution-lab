"""S1 diagnostic: does "shove instead of a short first-in open" survive whole-tournament evaluation?

Diagnostic only (thread "Rank frozen poker agents by cross-play", user 2026-12-24 15:31): never a candidate for
promotion; a positive result would only justify testing the change in the nine Level 1 fields.

Variant = frozen L1.1 (`e1b_hu_sc`) with ONE decision changed. When L1.1 is first to act preflop (nobody has
raised or called yet), with 4-6 players dealt in, an effective stack of 10-20 bb (min(own stack, largest other
live stack), sng.engine.depth_band "10-20bb", the band of the attribution), and L1.1 chooses a raise smaller
than all in, the raise becomes all in. Every other decision is L1.1's own. The inner agent is asked as usual,
so its internal state follows the hand.

Design (as instrument B): seed 9921, same lineup [variant, T1, variant, T1, variant, T1], same agent seeds,
seating and rotations as the stored B histories, so every tournament is paired with its control, the frozen
L1.1 tournament on the same deals. Until the rule first fires the two tournaments are identical (checked).
Reported per opponent (T1-icm, T1-payout) separately:
  payout per seat of L1.1's slots (variant - control), chips per seat (all-in adjusted bb, as B), with 95%
  intervals over the 60 blocks; how often the rule fires; in how many tournaments it fires and in how many the
  finishing order changes.

    python research/s1_shove_diag.py --opp T1-icm --out results/s1/s1_icm.json
"""
from __future__ import annotations

import argparse
import gzip
import json
import multiprocessing as mp
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402

import sng.engine as engine  # noqa: E402
from poker.environment.actions import RAISE, Action  # noqa: E402
from poker.strategy.equity import preflop_percentile_table  # noqa: E402
from research.t1_attr import L11, OPP, hist_path  # noqa: E402
from sng.config import SNGConfig  # noqa: E402
from sng.engine import depth_band, derive  # noqa: E402
from sng.runner import seating_for, summarise  # noqa: E402
from tournaments.opponents import make  # noqa: E402

SEED = 9921


class ShoveShortOpen:
    """L1.1 with first-in short opens (4-6 dealt, 10-20 bb effective) replaced by all in."""

    def __init__(self, inner):
        self.__dict__.update(inner=inner, fired=0, fired_hands=set(), hand_no=-1)

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def __setattr__(self, k, v):
        setattr(self.inner, k, v)

    def new_hand(self, seat, n):
        self.__dict__["hand_no"] = self.hand_no + 1
        self.inner.new_hand(seat, n)

    def end_hand(self, res):
        self.inner.end_hand(res)

    def act(self, obs):
        a = self.inner.act(obs)
        if (a.kind == RAISE and obs.can_raise and a.amount < obs.max_raise_to and obs.street == 0
                and 4 <= obs.n_players <= 6 and not any(e.kind in ("r", "c") for e in obs.history)):
            live = [i for i in range(obs.n_players) if obs.active[i] and i != obs.seat]
            eff = min(obs.my_stack + obs.my_bet, max(obs.stacks[i] + obs.bets[i] for i in live)) / obs.bb
            if depth_band(eff) == "10-20bb":
                self.__dict__["fired"] = self.fired + 1
                return Action(RAISE, obs.max_raise_to)
        return a


def _job(args):
    opp, t, cfg_d = args
    preflop_percentile_table()
    cfg = SNGConfig.from_dict(cfg_d)
    lineup = [L11, OPP[opp]] * 3
    out = []
    for r in range(cfg.entrants):
        agents = [make(spec, derive("sng-agent/1", SEED, t, r, e) % (2**31)) for e, spec in enumerate(lineup)]
        for e in (0, 2, 4):
            agents[e] = ShoveShortOpen(agents[e])
        h = engine.play_tournament(agents, seating_for(r, cfg.entrants), cfg, SEED, t, r)
        h["agents"] = ["s1:" + L11 if e % 2 == 0 else lineup[e] for e in range(6)]
        out.append((r, h, [agents[e].fired for e in (0, 2, 4)]))
    return t, out


def per_seat(h):
    s = summarise(h)
    pay = sum(h["payout"][e] for e in (0, 2, 4)) / 3 - 1.0
    chips = sum(s["adj_bb"][e] for e in (0, 2, 4)) / 3
    return pay, chips


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--opp", default="T1-icm", choices=list(OPP))
    ap.add_argument("--hist", default="/home/user/xplay/b9921")
    ap.add_argument("--blocks", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--save", default="/home/user/xplay/s1")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    ctrl = {}
    for line in gzip.open(hist_path(a.hist, a.opp), "rt"):
        T = json.loads(line)
        ctrl[(T["t"], T["rotation"])] = T
    cfg_d = next(iter(ctrl.values()))["config"]
    blocks = sorted({t for t, _ in ctrl})[: a.blocks or None]
    os.makedirs(a.save, exist_ok=True)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    t0 = time.time()
    rows = []
    with gzip.open(os.path.join(a.save, f"s1_9921_{a.opp}.jsonl.gz"), "wt") as fh, \
            mp.get_context("fork").Pool(a.workers) as pool:
        for done, (t, res) in enumerate(pool.imap_unordered(_job, [(a.opp, t, cfg_d) for t in blocks]), 1):
            for r, h, fired in res:
                fh.write(json.dumps(h, separators=(",", ":")) + "\n")
                c = ctrl[(t, r)]
                vp, vc = per_seat(h)
                cp, cc = per_seat(c)
                same = h["digest"] == c["digest"]
                rows.append({"t": t, "r": r, "fired": sum(fired), "identical": same,
                             "finish_changed": h["finish"] != c["finish"],
                             "d_pay": vp - cp, "d_chips": vc - cc, "var_pay": vp, "ctrl_pay": cp})
                if sum(fired) == 0 and not same:
                    raise SystemExit(f"t={t} r={r}: rule never fired but the tournament differs from B")
            print(f"[{done}/{len(blocks)}] t={t} {time.time() - t0:.0f}s", flush=True)
    by_t = {}
    for x in rows:
        by_t.setdefault(x["t"], []).append(x)
    ts = sorted(by_t)
    dp = np.array([np.mean([x["d_pay"] for x in by_t[t]]) for t in ts])
    dc = np.array([np.mean([x["d_chips"] for x in by_t[t]]) for t in ts])
    rng = np.random.default_rng(7)
    idx = rng.integers(0, len(ts), size=(4000, len(ts)))

    def ci(x):
        bs = x[idx].mean(1)
        return [float(np.quantile(bs, .025)), float(np.quantile(bs, .975))]

    hands_l11 = 0
    for c in ctrl.values():
        if c["t"] in by_t:
            hands_l11 += sum(1 for hd in c["hands"] for e in hd["entrants"] if e % 2 == 0)
    rep = {
        "opp": a.opp, "seed": SEED, "blocks": len(ts), "tournaments": len(rows),
        "payout_per_seat_variant_minus_control": {"mean": float(dp.mean()), "ci95": ci(dp)},
        "chips_per_seat_variant_minus_control": {"mean": float(dc.mean()), "ci95": ci(dc)},
        "variant_payout_per_seat": float(np.mean([x["var_pay"] for x in rows])),
        "control_payout_per_seat": float(np.mean([x["ctrl_pay"] for x in rows])),
        "rule_fired_total": int(sum(x["fired"] for x in rows)),
        "rule_fired_per_tournament": float(np.mean([x["fired"] for x in rows])),
        "tournaments_rule_fired": int(sum(x["fired"] > 0 for x in rows)),
        "tournaments_finish_changed": int(sum(x["finish_changed"] for x in rows)),
        "tournaments_identical": int(sum(x["identical"] for x in rows)),
        "l11_hands_in_control": hands_l11,
        "rows": rows,
    }
    json.dump(rep, open(a.out, "w"), indent=1)
    print(json.dumps({k: v for k, v in rep.items() if k != "rows"}, indent=1))


if __name__ == "__main__":
    main()


def board_report(opp, hist_dir="/home/user/xplay/b9921", save="/home/user/xplay/s1"):
    """Paired variant - control payout per seat with the RP1 board estimator (needs both .aivat.json caches)."""
    from research.rp1_variance import load
    v = load(os.path.join(save, f"s1_9921_{opp}.jsonl.gz"))
    c = load(hist_path(hist_dir, opp))
    ts = sorted(v)
    out = {}
    rng = np.random.default_rng(7)
    idx = rng.integers(0, len(ts), size=(4000, len(ts)))
    for est in ("raw", "allin", "board"):
        d = np.array([sum(v[t][est][e] - c[t][est][e] for e in (0, 2, 4)) / 3 for t in ts])
        bs = d[idx].mean(1)
        out[est] = {"mean": float(d.mean()), "ci95": [float(np.quantile(bs, .025)), float(np.quantile(bs, .975))]}
    return out
