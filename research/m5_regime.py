"""Regime detection test (M3/M5 named requirement "behavioural regime detection and sizing interpretation").

Table: the agent under test (slot 0, default `evr`, which carries poker.reads.regime.RegimeRead) + four
competent players + one named behaviour scenario (research/m5_fields.py FIELDS_LUNATIC). Each scenario logs its
true regime per hand (truth for scoring only). For every hand the observer and the scenario both played, the
observer's belief BEFORE that hand is scored against the truth:

  log loss / Brier  of P(true regime), against a constant-prior baseline (what we would believe with no reads)
  alarm mass        mean P(premium) + P(wide) while the truth is normal (should stay low; short-stack shoves
                    are labelled normal because they are often correct, so a read that flags them is wrong)
  detection mass    mean P(true regime) while the truth is premium or wide
  delay             hands from a true switch into premium / wide until P(true regime) > 0.5 (missed if never,
                    judged only with >= 10 hands after the switch)
  competent players the same alarm mass on the four competent players (all truth normal): the false-alarm base

    PYTHONPATH=. python research/m5_regime.py --seed 62 --blocks 10 --out results/m5_regime_62.json
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import defaultdict
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.reads.regime import PRIOR  # noqa: E402
from research.m5_fields import FIELDS_LUNATIC  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive, play_tournament  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402

REG = {"normal": "normal", "short_shove": "normal", "premium": "premium", "wide": "wide"}


def one(job):
    spec, field, seed, t, preset = job
    cfg = PRESETS[preset]
    acc = defaultdict(list)
    delays, missed = [], 0
    for r in range(cfg.entrants):
        lineup = [spec] + FIELDS_LUNATIC[field]
        agents = [make(s, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, s in enumerate(lineup)]
        h = play_tournament(agents, seating_for(r, cfg.entrants), cfg, seed, t, r)
        names = h["names"]
        rr = agents[0].regime
        scn = agents[5]
        pred = rr.pred.get(names[5], [])
        truth = dict(scn.truth)
        for k, p in enumerate(pred):
            if k not in truth:
                continue
            tr = REG[truth[k]]
            acc["ll"].append(-math.log(max(1e-6, p[tr])))
            acc["ll_prior"].append(-math.log(PRIOR[tr]))
            acc["brier"].append(sum((p[s] - (s == tr)) ** 2 for s in p))
            acc["brier_prior"].append(sum((PRIOR[s] - (s == tr)) ** 2 for s in PRIOR))
            if tr == "normal":
                acc["alarm"].append(p["premium"] + p["wide"])
                if truth[k] == "short_shove":
                    acc["alarm_short_shove"].append(p["premium"] + p["wide"])
            else:
                acc["detect"].append(p[tr])
                acc[f"detect_{tr}"].append(p[tr])
        for k0, reg in scn.switch_log:
            tr = REG[reg]
            if tr == "normal" or len(pred) - k0 < 10:
                continue
            hit = next((k - k0 for k in range(k0, len(pred)) if pred[k][tr] > 0.5), None)
            if hit is None:
                missed += 1
            else:
                delays.append(hit)
        for e in range(1, 5):
            for p in rr.pred.get(names[e], []):
                acc["alarm_competent"].append(p["premium"] + p["wide"])
    return field, dict(acc), delays, missed


def summ(v):
    return round(statistics.mean(v), 4) if v else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default="evr")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=10)
    ap.add_argument("--fields", nargs="+", default=list(FIELDS_LUNATIC))
    ap.add_argument("--preset", default="standard", help="SNG structure (sng/config.py), e.g. deep200")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    check_seed(a.seed)
    tot = {f: {"acc": defaultdict(list), "delays": [], "missed": 0} for f in a.fields}
    with Pool(4) as p:
        for f, acc, d, m in p.imap_unordered(one, [(a.spec, f, a.seed, t, a.preset) for f in a.fields for t in range(a.blocks)]):
            for k, v in acc.items():
                tot[f]["acc"][k] += v
            tot[f]["delays"] += d
            tot[f]["missed"] += m
    res = {"spec": a.spec, "preset": a.preset, "seed": a.seed, "blocks": a.blocks, "fields": {}}
    for f in a.fields:
        A = tot[f]["acc"]
        row = {k: summ(v) for k, v in A.items()}
        row["hands_scored"] = len(A.get("ll", []))
        row["switches_detected"] = len(tot[f]["delays"])
        row["switches_missed"] = tot[f]["missed"]
        row["median_delay_hands"] = statistics.median(tot[f]["delays"]) if tot[f]["delays"] else None
        res["fields"][f] = row
        print(f"{f:32s} n={row['hands_scored']:5d} ll {row.get('ll')} (prior {row.get('ll_prior')}) "
              f"alarm {row.get('alarm')} short {row.get('alarm_short_shove')} detect {row.get('detect')} "
              f"comp {row.get('alarm_competent')} sw {row['switches_detected']}/{row['switches_detected'] + row['switches_missed']} "
              f"delay {row['median_delay_hands']}", flush=True)
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
