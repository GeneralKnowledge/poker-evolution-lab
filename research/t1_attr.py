"""T1-icm vs L1.1 attribution on the instrument B histories (seed 9921, 3v3, 60 blocks x 6 rotations).

Diagnostic only. Two parts:

`describe` (histories only, no replay). Accounting, not action values: each hand's change in every entrant's
ICM equity (icm_before of the next hand; the final payout after the last hand) is summed per team and per hand
category, so the categories add up exactly to the team payout difference. Chips are the hand's payoffs (raw and
all-in adjusted). The ICM valuation between hands is a convention (ICM as the continuation value); in the
heads-up stage ICM is linear in chips, so a heads-up hand's ICM change is its chip change scaled, and the payout
advantage of how the match unfolds is spread across its hands. Frequencies (who does what, how often) are exact.

`counterfactual` (exact replay + rollouts): see research/t1_attr_cf.py.

    python research/t1_attr.py describe --hist /home/user/xplay/b9921 --opp T1-icm --out results/t1attr/describe_icm.json
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, ".")
from sng.engine import depth_band  # noqa: E402

L11 = "e1b_hu_sc"
OPP = {"T1-icm": "sngnet:training/checkpoints/sng_t1_icm.npz",
       "T1-payout": "sngnet:training/checkpoints/sng_t1_payout.npz"}


def hist_path(d, opp):
    tag = OPP[opp].replace(":", "_").replace("/", "_").replace(".", "_")
    return os.path.join(d, f"9921_{L11}__{tag}.jsonl.gz")


def first_action(h, seat_idx):
    """The first preflop action of PokerKit index seat_idx in hand h: f, c (call/limp/check), r, a (all in)."""
    stacks = h["stacks"]
    for st, s, k, amt in h["actions"]:
        if st == 0 and s == seat_idx:
            if k == "r" and allin_raise(h, s, amt):
                return "a"
            return k
    return None


def allin_raise(h, s, amt):
    """A preflop raise-to that puts the whole stack in (the ante is already posted)."""
    return amt >= h["stacks"][s] - h["antes"][s]


def hand_shape(h):
    """'pre_fold' (no flop, no all-in), 'pre_allin' (all in preflop), 'post' (saw a flop)."""
    preflop_allin = any(st == 0 and k == "r" and allin_raise(h, s, a) for st, s, k, a in h["actions"]) and \
        any(h["showdown"])
    if any(st >= 1 for st, *_ in h["actions"]):
        return "post"
    if preflop_allin or (any(h["showdown"]) and not any(st >= 1 for st, *_ in h["actions"])):
        return "pre_allin"
    return "pre_fold"


def describe(a):
    path = hist_path(a.hist, a.opp)
    acc = defaultdict(lambda: [0.0, 0.0, 0.0, 0])  # key -> [payout diff, chips diff bb, allin-adj chips diff bb, n]
    freq = defaultdict(lambda: defaultdict(float))
    n_t = 0
    totals = [0.0, 0.0]
    per_t = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))  # block t -> key -> [payout, chips]
    for line in gzip.open(path, "rt"):
        T = json.loads(line)
        n_t += 1
        team = [1 if spec == L11 else -1 for spec in T["agents"]]  # +1 L1.1, -1 opponent (by entrant)
        hands = T["hands"]
        nseat = len(T["seating"])
        ent_of_seat = T["seating"]
        for i, h in enumerate(hands):
            before = {ent_of_seat[s]: h["icm_before"][s] for s in range(nseat)}
            if i + 1 < len(hands):
                after = {ent_of_seat[s]: hands[i + 1]["icm_before"][s] for s in range(nseat)}
            else:
                after = {e: T["payout"][e] for e in range(nseat)}
            # per seat, in the units of B (opponent's payout per seat minus 1): (opp team - L1.1 team) / 6
            d_pay = sum(-team[e] * (after[e] - before[e]) for e in range(nseat)) / 6
            d_chip = sum(-team[e] * h["payoffs"][k] for k, e in enumerate(h["entrants"])) / h["bb"] / 6
            d_adj = sum(-team[e] * h["allin_adj"][k] for k, e in enumerate(h["entrants"])) / h["bb"] / 6
            m = len(h["entrants"])
            teams_in = {team[e] for e in h["entrants"]}
            eff = min(sorted(h["stacks"])[-2], max(h["stacks"])) / h["bb"]
            if m == 2:
                eff = min(h["stacks"]) / h["bb"]
            band = depth_band(eff)
            if m == 2 and len(teams_in) == 2:
                btn = m - 1  # PokerKit HU: index 1 = button
                btn_team = "L1.1" if team[h["entrants"][btn]] == 1 else a.opp
                fa = first_action(h, btn)
                key_hu = f"HU mixed | button {btn_team} {fa}"
                shape = hand_shape(h)
                keys = ["HU mixed", key_hu, f"{key_hu} | {shape}", f"HU mixed | band {band}",
                        f"HU mixed | button {btn_team} | band {band}"]
                # responses
                if btn_team == "L1.1":
                    freq[f"L1.1 button {band}"][fa] += 1
                    if fa == "r":
                        resp = first_action_after(h, 0, after_raise=True)
                        freq[f"{a.opp} BB vs L1.1 min-raise {band}"][resp] += 1
                else:
                    freq[f"{a.opp} button {band}"][fa] += 1
                    if fa == "a":
                        freq[f"L1.1 BB vs {a.opp} shove {band}"][first_action_after(h, 0)] += 1
            elif m == 2:
                keys = ["HU same team"]
            else:
                shape = hand_shape(h)
                keys = [f"{m} left", f"{m} left | {shape}", f"multi | {shape}"]
                if shape == "pre_fold":
                    win = max(range(m), key=lambda k: h["payoffs"][k])
                    last_r = [(s_, amt) for st, s_, k_, amt in h["actions"] if k_ == "r"]
                    how = "walk" if not last_r else ("shove" if allin_raise(h, *last_r[-1]) else "raise")
                    wt = "L1.1" if team[h["entrants"][win]] == 1 else a.opp
                    keys.append(f"multi | pre_fold | won by {wt} {how}")
            for k in keys:
                v = acc[k]
                v[0] += d_pay
                v[1] += d_chip
                v[2] += d_adj
                v[3] += 1
                pt = per_t[T["t"]][k]
                pt[0] += d_pay
                pt[1] += d_chip
            pt = per_t[T["t"]]["TOTAL"]
            pt[0] += d_pay
            pt[1] += d_chip
            totals[0] += d_pay
            totals[1] += d_chip
        freq["HU reached"]["mixed" if any(len(h["entrants"]) == 2 and len({team[e] for e in h["entrants"]}) == 2
                                          for h in hands) else "same/none"] += 1
    import numpy as np
    blocks = sorted(per_t)
    rng = np.random.default_rng(7)
    idx = rng.integers(0, len(blocks), size=(2000, len(blocks)))

    def ci(key, c):
        x = np.array([per_t[b][key][c] if key in per_t[b] else 0.0 for b in blocks]) / 6  # 6 rotations/block
        bs = x[idx].mean(1)
        return [float(np.quantile(bs, 0.025)), float(np.quantile(bs, 0.975))]
    out = {"opp": a.opp, "tournaments": n_t, "total_ci": {"payout": ci("TOTAL", 0), "chips": ci("TOTAL", 1)},
           "total_payout_per_seat": totals[0] / n_t, "total_chips_bb_per_seat": totals[1] / n_t,
           "by": {k: {"payout_per_seat": v[0] / n_t, "chips_bb_per_seat": v[1] / n_t,
                      "allin_adj_chips_bb_per_seat": v[2] / n_t, "hands": v[3],
                      "payout_ci": ci(k, 0), "chips_ci": ci(k, 1)} for k, v in sorted(acc.items())},
           "freq": {k: dict(v) for k, v in sorted(freq.items())}}
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump(out, open(a.out, "w"), indent=1)
    print(f"{a.opp}: {n_t} tournaments, payout/seat {out['total_payout_per_seat']:+.3f} {out['total_ci']['payout']}, "
          f"chips/seat {out['total_chips_bb_per_seat']:+.2f} bb")
    for k, v in out["by"].items():
        lo, hi = v["payout_ci"]
        print(f"  {k:55s} pay {v['payout_per_seat']:+.4f} [{lo:+.3f},{hi:+.3f}] chips "
              f"{v['chips_bb_per_seat']:+.2f} adj {v['allin_adj_chips_bb_per_seat']:+.2f} n={v['hands']}")
    for k, v in out["freq"].items():
        tot = sum(v.values())
        print(f"  {k:45s} " + " ".join(f"{x}:{c / tot:.2f}" for x, c in sorted(v.items(), key=lambda z: str(z[0])))
              + f" (n={int(tot)})")


def first_action_after(h, seat_idx, after_raise=False):
    """Seat's first preflop action that comes after someone else's raise (its response)."""
    seen_raise = False
    for st, s, k, amt in h["actions"]:
        if st != 0:
            break
        if s != seat_idx and k == "r":
            seen_raise = True
        elif s == seat_idx and seen_raise:
            if k == "r" and allin_raise(h, s, amt):
                return "a"
            return k
    return None


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("describe")
    d.add_argument("--hist", default="/home/user/xplay/b9921")
    d.add_argument("--opp", default="T1-icm", choices=list(OPP))
    d.add_argument("--out", required=True)
    a = ap.parse_args()
    describe(a)


if __name__ == "__main__":
    main()
