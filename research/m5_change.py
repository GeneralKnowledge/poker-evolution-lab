"""M5 change test (basic): how fast the player model notices that an opponent changed, and how often it
raises a false alarm on players that did not change.

Slot 0 = `ev:9999` (the Level 1 reference's play with the M3 player model attached, never using it) or any
agent exposing `reads` (poker.reads.player.PlayerModel). Opponents from research/m5_fields.py; the switchers
and tilters log their true change points (truth for scoring only).

Only changes followed by at least 30 hands of the new behaviour are judged (others are counted as not judged).
Delay = hands from a true change to the first detection on that player after it (missed if none before the next
change or the end). False alarms = detections on players with no change in the preceding 60 hands, per 100
observed hands.

    PYTHONPATH=. python research/m5_change.py --seed 53 --blocks 10 --out results/m5_change_53.json
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from multiprocessing import Pool

sys.path.insert(0, ".")
from research.m5_fields import FIELDS_M5  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive, play_tournament  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402


def one(job):
    spec, field, seed, t = job
    cfg = PRESETS["standard"]
    out = {"delays": [], "missed": 0, "false_alarms": 0, "stable_hands": 0, "too_late": 0}
    for r in range(cfg.entrants):
        lineup = [spec] + FIELDS_M5[field]
        agents = [make(s, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, s in enumerate(lineup)]
        h = play_tournament(agents, seating_for(r, cfg.entrants), cfg, seed, t, r)
        names = h["names"]
        log = agents[0].reads.change_log  # (player name, stat, that player's hand count at detection)
        for e in range(1, cfg.entrants):
            truth = [k for k, _ in getattr(agents[e], "switch_log", [])]
            det = sorted({k for n, _s, k in log if n == names[e]})
            seen = agents[e].hand_no if hasattr(agents[e], "hand_no") else agents[0].reads.hands(names[e])
            for i, k in enumerate(truth):
                nxt = truth[i + 1] if i + 1 < len(truth) else 10**9
                if min(nxt, seen) - k < 30:  # fewer than 30 hands of the new behaviour: not judged
                    out["too_late"] += 1
                    continue
                hit = [d for d in det if k <= d < nxt]
                if hit:
                    out["delays"].append(hit[0] - k)
                else:
                    out["missed"] += 1
            fa = [d for d in det if not any(0 <= d - k < 60 for k in truth)]
            out["false_alarms"] += len(fa)
            out["stable_hands"] += max(0, seen - 60 * len(truth))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default="ev:9999")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=10)
    ap.add_argument("--fields", nargs="+", default=list(FIELDS_M5))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    check_seed(a.seed)
    tot = {"delays": [], "missed": 0, "false_alarms": 0, "stable_hands": 0, "too_late": 0}
    with Pool(4) as p:
        for o in p.imap(one, [(a.spec, f, a.seed, t) for f in a.fields for t in range(a.blocks)]):
            tot["delays"] += o["delays"]
            for k in ("missed", "false_alarms", "stable_hands", "too_late"):
                tot[k] += o[k]
    d = tot["delays"]
    res = {"spec": a.spec, "seed": a.seed, "blocks": a.blocks, "changes": len(d) + tot["missed"],
           "detected": len(d), "missed": tot["missed"], "not_judged_under_30_hands_after": tot["too_late"],
           "median_delay_hands": statistics.median(d) if d else None,
           "false_alarms_per_100_hands": round(100 * tot["false_alarms"] / max(1, tot["stable_hands"]), 3)}
    print(json.dumps(res))
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
