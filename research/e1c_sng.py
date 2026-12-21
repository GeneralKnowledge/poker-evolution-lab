"""E1-C integrated tournament baseline (experiments/e1c_prereg.md), six-entrant SNG tables.

Copy of research/e2a_cold_start.py with E1-C arms. Original E2-A docstring follows.

Every agent is created fresh for every tournament (sng.runner), so each tournament is a cold start.
Slot 0 arms on identical seeds, seats and cards:
  static  = E1-A with opponent adaptation off (mathematical_frozen)
  E1-A    = frozen incumbent (mathematical)              <- control
  E1-B    = e1b:conf,0.4 (PR 17)
  cold    = cold:0.4,asym (poker/agents/coldstart.py, v2: fold-more only)
Fields: soft (E1 table), competent (five styles), deceptive (value bettor, bluffer, switcher, baitswitch,
showbluffer). Outputs payout return (tournament utility) and slot-0 chip results by hand-index window.
"""
import argparse
import gzip
import json
import math
import os
import sys
from collections import defaultdict

sys.path.insert(0, ".")
from sng.runner import _block_means, mean_ci, paired as _paired, run_sng  # noqa: E402


def paired(a, b, slot=0):
    """sng.runner.paired plus chip EV: all-in-adjusted big blinds per tournament, paired by block."""
    out = _paired(a, b, slot)
    d = [x - y for x, y in zip(_block_means(a["_blocks"], "adj_bb", slot), _block_means(b["_blocks"], "adj_bb", slot))]
    m, lo, hi = mean_ci(d)
    out["chip_ev_bb_per_sng"] = {"diff": m, "ci95": [lo, hi]}
    return out

ARMS = {"E1-A": "mathematical", "HU-fix": "e1a_hu", "E1-B": "e1b:conf,0.4", "ICM0": "icm0", "ICM0+HU": "icm0_hu", "E1-B+HU": "e1b_hu", "E1-C": "e1c"}
CONFIRM_ARMS = ["E1-A", "HU-fix", "E1-B", "ICM0", "E1-B+HU", "E1-C"]  # amendment 1: ICM0+HU dropped
FIELDS = {
    "soft": ["random", "station", "tight", "aggressive", "balanced"],
    "competent": ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"],
    "deceptive": ["profile:value", "profile:bluffer", "profile:switch", "baitswitch", "showbluffer"],
    # Weak Player League (poker/agents/weak_league.py): five tables of one profile, one mixed table
    **{f"weak_{k}": [f"weak:{k}"] * 5 for k in ("station", "passive", "lag", "fitfold", "beginner")},
    "weak_mixed": ["weak:station", "weak:passive", "weak:lag", "weak:fitfold", "weak:beginner"],
}
WINDOWS = [(0, 20), (20, 50), (50, 100), (100, 10**9)]


def curve(path):
    """slot-0 entrant: all-in-adjusted bb per hand by hand-index window, per (t, rotation)."""
    out = {}
    for line in gzip.open(path, "rt"):
        h = json.loads(line)
        acc = defaultdict(lambda: [0.0, 0])
        for k, hd in enumerate(h["hands"]):
            if 0 not in hd["entrants"]:
                break
            i = hd["entrants"].index(0)
            w = next(j for j, (lo, hi) in enumerate(WINDOWS) if lo <= k < hi)
            acc[w][0] += hd["allin_adj"][i] / hd["bb"]
            acc[w][1] += 1
        out[(h["t"], h["rotation"])] = dict(acc)
    return out


def _from_hist(path, lineup, seed, blocks):
    """Rebuild run_sng's result from an existing history file (same seed and block count)."""
    from sng.config import SNGConfig
    from sng.runner import aggregate, blocks_from_histories
    cfg = SNGConfig()
    b = blocks_from_histories(path)
    assert len(b) == blocks, (path, len(b), blocks)
    res = aggregate(lineup, b, cfg)
    res.update({"seed": seed, "tournaments_per_rotation": blocks, "config": cfg.to_dict(), "seconds": 0.0, "_blocks": b})
    return res


def breakdown(path):
    """slot-0 all-in-adjusted bb/100 by position, stack depth (bb) and tournament stage (descriptive)."""
    from poker.agents.e1c import seat_name_fixed
    from sng.engine import depth_band
    acc = defaultdict(lambda: [0.0, 0])
    for line in gzip.open(path, "rt"):
        h = json.loads(line)
        for hd in h["hands"]:
            if 0 not in hd["entrants"]:
                break
            i = hd["entrants"].index(0)
            n = len(hd["entrants"])
            x = hd["allin_adj"][i] / hd["bb"]
            for key in (("pos", seat_name_fixed(i, n) if n in (2, 6) else f"{n}h-seat{i}"),
                        ("depth", depth_band(hd["stacks"][i] / hd["bb"])), ("stage", hd["stage"])):
                a = acc[key]
                a[0] += x
                a[1] += 1
    out = defaultdict(dict)
    for (kind, k), (tot, n) in acc.items():
        out[kind][k] = {"hands": n, "bb100": 100 * tot / n}
    return dict(out)


def curve_diff(ca, cb):
    """Per window: paired mean of (bb/hand in a) - (bb/hand in b) over tournaments both reached, x100."""
    res = {}
    for j, (lo, hi) in enumerate(WINDOWS):
        d = []
        for key in ca:
            a, b = ca[key].get(j), cb.get(key, {}).get(j)
            if a and b and a[1] and b[1]:
                d.append(100 * (a[0] / a[1] - b[0] / b[1]))
        if len(d) > 2:
            m = sum(d) / len(d)
            se = math.sqrt(sum((x - m) ** 2 for x in d) / (len(d) - 1) / len(d))
            res[f"{lo}-{hi if hi < 10**9 else 'end'}"] = {"n": len(d), "diff_bb100": m, "ci95": [m - 1.96 * se, m + 1.96 * se]}
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=200)
    ap.add_argument("--fields", nargs="+", default=list(FIELDS))
    ap.add_argument("--confirm", action="store_true")
    ap.add_argument("--reuse", action="store_true", help="reuse an arm's existing history file (same seed/blocks)")
    ap.add_argument("--hist-dir", default="/home/user/dis/e1c")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.hist_dir, exist_ok=True)
    out = {"seed": a.seed, "blocks": a.blocks, "fields": {}}
    breakdowns = {}
    for f in a.fields:
        runs, curves = {}, {}
        for arm, spec in ARMS.items():
            if a.confirm and arm not in CONFIRM_ARMS:
                continue
            hp = os.path.join(a.hist_dir, f"{a.seed}_{f}_{arm}.jsonl.gz")
            if a.reuse and os.path.exists(hp):
                r = _from_hist(hp, [spec] + FIELDS[f], a.seed, a.blocks)
            else:
                r = run_sng([spec] + FIELDS[f], a.seed, a.blocks, "standard", workers=4, histories=hp,
                        allow_confirm=a.confirm)
            runs[arm], curves[arm] = r, curve(hp)
            breakdowns.setdefault(f, {})[arm] = breakdown(hp)
            print(f, arm, round(r["agents"][0]["payout_return"], 3), f"{r['seconds']:.0f}s", flush=True)
        fo = {"breakdown": breakdowns[f], "payout_return": {k: v["agents"][0]["payout_return"] for k, v in runs.items()}, "paired": {}, "curves": {}}
        for arm in runs:
            if arm != "E1-A":
                fo["paired"][f"{arm} - E1-A"] = paired(runs[arm], runs["E1-A"], 0)
                fo["curves"][f"{arm} - E1-A"] = curve_diff(curves[arm], curves["E1-A"])
        for arm in ("HU-fix", "E1-B", "ICM0", "ICM0+HU", "E1-B+HU"):
            if arm in runs:
                fo["paired"][f"E1-C - {arm}"] = paired(runs["E1-C"], runs[arm], 0)
        for arm in ("HU-fix", "E1-B"):
            fo["paired"][f"E1-B+HU - {arm}"] = paired(runs["E1-B+HU"], runs[arm], 0)
        out["fields"][f] = fo
        for k, v in fo["paired"].items():
            pr = v["payout_return"]
            print(f"  {f} {k}: payout {pr['diff']:+.3f} [{pr['ci95'][0]:+.3f}, {pr['ci95'][1]:+.3f}]", flush=True)
        for k, v in fo["curves"].items():
            print(f"  {f} {k} curve: " + "  ".join(f"{w} {x['diff_bb100']:+.0f}" for w, x in v.items()), flush=True)
        json.dump(out, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
