"""E2-B: opponent identification and confidence calibration (experiments/e2b_identify_prereg.md).

An observer (cold:0 = E1-A decisions + the TableModel's extra counters) plays 300-hand cash sessions at
tables of five opponents drawn at random from a type pool, seats rotating every hand. After chosen hand
counts it snapshots, for every opponent, only what it has observed: (hits, chances) for vpip, pfr, agg,
fold_to_bet, wtsd, cbet, fold_to_3bet, stab (bets when checked to) and bet-then-fold evidence.

Classifier: naive Bayes with a beta-binomial likelihood per type and statistic, fitted on TRAIN seeds
(>= 10000) only, so small counts give wide likelihoods (honest uncertainty). Baseline: the same model with
plain binomial likelihoods at the type means (no between-player spread) -> expected overconfident.
Open set: style-switchers and a novel profile, never in training: a calibrated model should not be sure.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import defaultdict
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.environment.game import play_hand  # noqa: E402
from tournaments.opponents import make  # noqa: E402
from tournaments.runner import deck_for  # noqa: E402

TYPES = ["random", "station", "tight", "aggressive", "balanced", "style:tight", "style:aggressive",
         "style:bluffer", "style:positional", "style:adaptive", "mathematical",
         "profile:value", "profile:bluffer", "profile:aggbal", "profile:station"]
FAMILY = {"random": "loose-passive", "station": "loose-passive", "profile:station": "loose-passive",
          "tight": "tight-value", "profile:value": "tight-value", "style:tight": "tight-value",
          "aggressive": "aggressive", "profile:bluffer": "aggressive", "profile:aggbal": "aggressive",
          "style:aggressive": "aggressive", "style:bluffer": "aggressive",
          "balanced": "regular", "style:positional": "regular", "style:adaptive": "regular", "mathematical": "regular"}
OPEN = ["profile:switch", "baitswitch", "showbluffer", "profile:novel"]
STATS = ["vpip", "pfr", "agg", "fold_to_bet", "wtsd", "cbet", "fold_to_3bet", "stab", "betfold"]
CHECK = [10, 20, 50, 100, 200, 300]
HANDS = 300


def counts(model, name):
    ps = model.players[name]
    out = {s: (ps.stats[s].hits, ps.stats[s].chances) for s in STATS[:7]}
    out["stab"] = tuple(model.stab[name])
    out["betfold"] = tuple(model.bluff[name])
    return out


def session(args):
    seed, idx, pool = args
    from poker.strategy.equity import preflop_percentile_table
    preflop_percentile_table()
    rng = random.Random(seed * 1_000_003 + idx)
    opp = [rng.choice(pool) for _ in range(5)]
    lineup = ["cold:0"] + opp
    agents = [make(s, seed * 7919 + idx * 31 + i) for i, s in enumerate(lineup)]
    names = [f"P{i + 1}" for i in range(6)]
    obs = agents[0]
    snaps = []
    for h in range(HANDS):
        deck = deck_for(seed, idx * HANDS + h)
        r = h % 6
        order = [(i + r) % 6 for i in range(6)]
        play_hand([agents[i] for i in order], deck, players=[names[i] for i in order])
        if h + 1 in CHECK:
            for i in range(1, 6):
                snaps.append({"seed": seed, "table": idx, "type": opp[i - 1], "n": h + 1,
                              "counts": counts(obs.model, names[i])})
    return snaps


def collect(seeds, tables, pool, workers=4):
    jobs = [(s, i, pool) for s in seeds for i in range(tables)]
    out = []
    with Pool(workers) as p:
        for snaps in p.imap_unordered(session, jobs):
            out += snaps
    return out


# ---------- beta-binomial naive Bayes ----------
def lbeta(a, b):
    return math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)


def fit(train):
    """Per type and stat: (alpha, beta) by moments over 300-hand rates, between-player spread kept."""
    final = [x for x in train if x["n"] == HANDS]
    model = {}
    for t in TYPES:
        rows = [x["counts"] for x in final if x["type"] == t]
        model[t] = {}
        for s in STATS:
            rates = [h / c for h, c in (r[s] for r in rows) if c >= 5]
            if len(rates) < 3:
                model[t][s] = (1.0, 1.0)
                continue
            m = min(max(sum(rates) / len(rates), 0.01), 0.99)
            v = sum((x - m) ** 2 for x in rates) / (len(rates) - 1)
            mean_n = sum(c for h, c in (r[s] for r in rows) if c >= 5) / len(rates)
            v = max(v - m * (1 - m) / mean_n, 1e-4)  # remove binomial noise from the spread
            k = min(max(m * (1 - m) / v - 1, 2.0), 500.0)
            model[t][s] = (m * k, (1 - m) * k)
    return model


TEMP = {"tau": 1.0}  # likelihood temper (correlated statistics), fitted on a separate train seed


def posterior(model, c, plug_in=False):
    tau = 1.0 if plug_in else TEMP["tau"]
    lp = {}
    for t, par in model.items():
        x = 0.0
        for s in STATS:
            h, n = c[s]
            a, b = par[s]
            if plug_in:
                p = min(max(a / (a + b), 1e-3), 1 - 1e-3)
                x += h * math.log(p) + (n - h) * math.log(1 - p)
            else:
                x += lbeta(a + h, b + n - h) - lbeta(a, b)
        lp[t] = tau * x
    mx = max(lp.values())
    z = sum(math.exp(v - mx) for v in lp.values())
    return {t: math.exp(v - mx) / z for t, v in lp.items()}


def metrics(model, rows, plug_in=False):
    out = {}
    for n in CHECK:
        sub = [r for r in rows if r["n"] == n]
        if not sub:
            continue
        acc = fam = brier = nll = conf = 0.0
        bins = defaultdict(lambda: [0, 0.0, 0.0])
        for r in sub:
            p = posterior(model, r["counts"], plug_in)
            top = max(p, key=p.get)
            ok = top == r["type"]
            acc += ok
            fp = defaultdict(float)
            for t, v in p.items():
                fp[FAMILY[t]] += v
            fam += max(fp, key=fp.get) == FAMILY[r["type"]]
            conf += p[top]
            brier += sum((v - (t == r["type"])) ** 2 for t, v in p.items())
            nll += -math.log(max(p[r["type"]], 1e-12))
            b = min(int(p[top] * 10), 9)
            bins[b][0] += 1
            bins[b][1] += p[top]
            bins[b][2] += ok
        N = len(sub)
        ece = sum(abs(v[1] - v[2]) for v in bins.values()) / N
        out[n] = {"n_rows": N, "accuracy": acc / N, "family_accuracy": fam / N, "mean_confidence": conf / N,
                  "ece": ece, "brier": brier / N, "nll": nll / N}
    return out


def open_set(model, rows):
    out = {}
    for n in CHECK:
        sub = [r for r in rows if r["n"] == n]
        if sub:
            confs = [max(posterior(model, r["counts"]).values()) for r in sub]
            out[n] = {"n_rows": len(sub), "mean_max_posterior": sum(confs) / len(confs),
                      "share_over_0.9": sum(c > 0.9 for c in confs) / len(confs)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-seeds", type=int, nargs="+", default=[10001, 10002])
    ap.add_argument("--train-tables", type=int, default=150)
    ap.add_argument("--calib-seed", type=int, default=10003)
    ap.add_argument("--eval-seeds", type=int, nargs="+", required=True)
    ap.add_argument("--eval-tables", type=int, default=100)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    from experience.seeds import purpose_of_seed
    assert all(purpose_of_seed(s) == "train" for s in a.train_seeds + [a.calib_seed])
    assert all(purpose_of_seed(s) in ("monitor", "confirm") for s in a.eval_seeds)
    train = collect(a.train_seeds, a.train_tables, TYPES)
    model = fit(train)
    cal = collect([a.calib_seed], a.train_tables // 3, TYPES)
    scores = {}
    for tau in [1.0, 0.8, 0.6, 0.5, 0.4, 0.3, 0.2]:
        TEMP["tau"] = tau
        scores[tau] = sum(metrics(model, cal)[n]["nll"] for n in CHECK)
    TEMP["tau"] = min(scores, key=scores.get)
    print("tau", TEMP["tau"], flush=True)
    ev = collect(a.eval_seeds, a.eval_tables, TYPES)
    op = collect([s + 0 for s in a.eval_seeds], a.eval_tables // 4, OPEN)
    res = {"train_rows": len(train), "eval_rows": len(ev), "model": model, "tau": TEMP["tau"],
           "bayes": metrics(model, ev), "plug_in_baseline": metrics(model, ev, plug_in=True),
           "open_set": open_set(model, op),
           "open_set_by_type": {t: open_set(model, [r for r in op if r["type"] == t]) for t in OPEN}}
    conf = defaultdict(lambda: defaultdict(int))
    for r in ev:
        if r["n"] == HANDS:
            p = posterior(model, r["counts"])
            conf[r["type"]][max(p, key=p.get)] += 1
    res["confusion_300"] = {k: dict(v) for k, v in conf.items()}
    json.dump(res, open(a.out, "w"), indent=1)
    for name in ("bayes", "plug_in_baseline"):
        print(name)
        for n, m in res[name].items():
            print(f"  n={n:3d} acc {m['accuracy']:.2f} family {m['family_accuracy']:.2f} conf {m['mean_confidence']:.2f} "
                  f"ECE {m['ece']:.3f} brier {m['brier']:.3f} nll {m['nll']:.2f}")
    print("open set")
    for n, m in res["open_set"].items():
        print(f"  n={n:3d} max posterior {m['mean_max_posterior']:.2f} share>0.9 {m['share_over_0.9']:.2f}")


if __name__ == "__main__":
    main()
