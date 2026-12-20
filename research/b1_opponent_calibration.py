"""Experiment B1 (communication between specialists), EXPLORATORY, dev seeds 444 (fit) / 445 (check) / 446-447 (match).

Question: does E1-A's range specialist become better calibrated, and play better, when it receives the opponent
reader's belief about the player who bet, compared with the same calibration layer without it (PR 11)?

Opponent belief q = the P2 per-opponent model's probability that this bettor bets/raises in the context of the bet
(street, position class, size faced), from earlier hands only (public actions; no hidden cards). High q = a player who
bets this spot often = a wider betting range.

  collect  E1-A post-flop decisions facing a bet: belief, q, reader sample size, oracle equity (evaluation only)
  fit      calibration shift by belief decile (no communication) vs by belief decile x q band (communication)
  match    `mathematical_cal_opp` vs `mathematical_cal` (the B1 comparison) and vs frozen E1-A, paired

    python research/b1_opponent_calibration.py collect 444 /home/user/b1_fit.pkl
    python research/b1_opponent_calibration.py collect 445 /home/user/b1_check.pkl
    python research/b1_opponent_calibration.py fit /home/user/b1_fit.pkl /home/user/b1_check.pkl
    python research/b1_opponent_calibration.py match results/b1_match.json
"""
from __future__ import annotations

import json
import math
import multiprocessing as mp
import os
import pickle
import random
import statistics
import sys
import zlib
from collections import defaultdict

sys.path.insert(0, ".")

from poker.agents.calibrated import OpponentReader  # noqa: E402

TABLES = {
    "soft": ["random", "station", "tight", "aggressive", "balanced"],
    "styles": ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"],
    "adversarial": ["baitswitch", "baitswitch", "showbluffer", "showbluffer", "balanced"],
    "5xE1-A": ["mathematical"] * 5,
}
DECKS = int(os.environ.get("B1_DECKS", 1500))
Q_BANDS = (0.25, 0.45)  # q < .25 rarely bets here, .25-.45, > .45 bets often


def qband(q):
    return 0 if q < Q_BANDS[0] else 1 if q < Q_BANDS[1] else 2


class Rec:
    def __init__(self, inner):
        self.inner, self.cur = inner, []
        self.reader = OpponentReader()

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def new_hand(self, seat, n):
        self.cur = []
        self.inner.new_hand(seat, n)

    def act(self, obs):
        a = self.inner.act(obs)
        if obs.street >= 1 and obs.to_call > 0:
            q, n = self.reader.bettor_belief(obs)
            self.cur.append({"belief": self.inner.last.get("eq"), "q": q, "n": n, "street": obs.street,
                             "price": obs.to_call / (obs.pot + obs.to_call), "action": a.kind, "seat": obs.seat,
                             "board": list(obs.board), "active": list(obs.active)})
        return a

    def end_hand(self, result):
        self.reader.update(result)
        self.inner.end_hand(result)


def _collect(args):
    from poker.environment.game import play_hand
    from poker.strategy.equity import showdown_equity
    from tournaments.opponents import make
    from tournaments.runner import deck_for
    from tournaments.seating import rotations
    table, seed = args
    rng = random.Random(zlib.crc32(f"b1|{table}|{seed}".encode()))
    subj = Rec(make("mathematical", seed * 10))
    agents = [subj] + [make(o, seed * 10 + 1 + j) for j, o in enumerate(TABLES[table])]
    rows = []
    for k in range(DECKS):
        deck = deck_for(seed, k)
        for r, rot in enumerate(rotations(6)):
            for i, ag in enumerate(agents):
                ag.rng.seed(seed * 1_000_003 + k * 31 + i * 7 + r)
            rec = play_hand([agents[a] for a in rot], deck, rng=random.Random(seed + k * 6 + r))
            for d in subj.cur:
                holes = [rec.hole[s] if d["active"][s] else None for s in range(6)]
                d["oracle"] = showdown_equity(holes, d["board"], 200, rng)[d["seat"]]
                d["table"] = table
                rows.append({k2: v for k2, v in d.items() if k2 not in ("board", "active")})
    return rows


def collect(seed, out):
    with mp.get_context("fork").Pool(4) as pool:
        rows = [r for rs in pool.imap_unordered(_collect, [(t, seed) for t in TABLES]) for r in rs]
    pickle.dump(rows, open(out, "wb"))
    print("collected", len(rows), "q bands", [sum(1 for r in rows if qband(r["q"]) == b) for b in range(3)])


def _fit_table(rows, keyf, shrink=20):
    acc = defaultdict(list)
    for d in rows:
        acc[keyf(d)].append(d["oracle"] - d["belief"])
    return {k: (sum(v) / len(v)) * len(v) / (len(v) + shrink) for k, v in acc.items()}, {k: len(v) for k, v in acc.items()}


def _calerr(pred, oracle):
    bins = defaultdict(list)
    for p, o in zip(pred, oracle):
        bins[min(9, int(p * 10))].append(o - p)
    n = len(pred)
    return {"bias": statistics.fmean(p - o for p, o in zip(pred, oracle)),
            "calibration_error": sum(abs(statistics.fmean(v)) * len(v) for v in bins.values()) / n,
            "mse": statistics.fmean((p - o) ** 2 for p, o in zip(pred, oracle))}


def fit(fit_path, check_path, out="results/b1_calibration.json"):
    fr, ch = pickle.load(open(fit_path, "rb")), pickle.load(open(check_path, "rb"))
    dec = lambda d: min(9, int(d["belief"] * 10))
    no_comm, n0 = _fit_table(fr, lambda d: (dec(d),))
    comm, n1 = _fit_table(fr, lambda d: (dec(d), qband(d["q"])))
    apply0 = lambda d: min(1, max(0, d["belief"] + no_comm.get((dec(d),), 0)))
    apply1 = lambda d: min(1, max(0, d["belief"] + comm.get((dec(d), qband(d["q"])), no_comm.get((dec(d),), 0))))
    rep = {}
    for name, rows in (("fit_444", fr), ("check_445", ch)):
        o = [d["oracle"] for d in rows]
        r = {"raw": _calerr([d["belief"] for d in rows], o), "calibrated (no communication)": _calerr([apply0(d) for d in rows], o),
             "calibrated + opponent belief": _calerr([apply1(d) for d in rows], o)}
        for t in TABLES:
            idx = [i for i, d in enumerate(rows) if d["table"] == t]
            if idx:
                oo = [o[i] for i in idx]
                r[t] = {"raw": _calerr([rows[i]["belief"] for i in idx], oo),
                        "no_comm": _calerr([apply0(rows[i]) for i in idx], oo),
                        "comm": _calerr([apply1(rows[i]) for i in idx], oo),
                        "q_mean": statistics.fmean(rows[i]["q"] for i in idx)}
        rep[name] = r
    table = {"fitted_on": "dev seed 444 (research/b1_opponent_calibration.py)", "q_bands": Q_BANDS,
             "shift_by_decile": {str(k[0]): v for k, v in no_comm.items()},
             "shift_by_decile_qband": {f"{k[0]},{k[1]}": v for k, v in comm.items()},
             "counts": {f"{k[0]},{k[1]}": v for k, v in n1.items()}}
    json.dump(table, open("results/b1_calibration_table.json", "w"), indent=1)
    json.dump({"status": "EXPLORATORY: dev seeds 444 fit / 445 check", "report": rep}, open(out, "w"), indent=1)
    for name, r in rep.items():
        print(name, {k: {m: round(x, 4) for m, x in v.items()} for k, v in r.items() if k in
                     ("raw", "calibrated (no communication)", "calibrated + opponent belief")})
        for t in TABLES:
            if t in r:
                print("  ", t, "q", round(r[t]["q_mean"], 3), {m: round(r[t][m]["calibration_error"], 4) for m in ("raw", "no_comm", "comm")},
                      "bias", {m: round(r[t][m]["bias"], 3) for m in ("raw", "no_comm", "comm")})


def match(out):
    from tournaments.runner import paired_diff, run_match
    res = {}
    for t, opps in TABLES.items():
        for s in (446, 447):
            m_comm = run_match(["mathematical_cal_opp"] + opps, 1000, s, workers=4, chunk=50)
            m_cal = run_match(["mathematical_cal"] + opps, 1000, s, workers=4, chunk=50)
            m_e1a = run_match(["mathematical"] + opps, 1000, s, workers=4, chunk=50)
            for name, a, b in (("comm_vs_cal", m_comm, m_cal), ("comm_vs_e1a", m_comm, m_e1a), ("cal_vs_e1a", m_cal, m_e1a)):
                d = paired_diff(a, b)
                res.setdefault(name, {}).setdefault(t, []).append({"seed": s, **d})
                print(name, t, s, f"{d['diff_bb_per_100']:+.1f} [{d['ci95'][0]:+.1f}, {d['ci95'][1]:+.1f}]", flush=True)
    summary = {}
    for name, per in res.items():
        tabs = {}
        for t, rows in per.items():
            m = sum(r["diff_bb_per_100"] for r in rows) / len(rows)
            se = math.sqrt(sum(((r["ci95"][1] - r["ci95"][0]) / 3.92) ** 2 for r in rows)) / len(rows)
            tabs[t] = {"mean": m, "ci95": [m - 1.96 * se, m + 1.96 * se]}
        m = sum(v["mean"] for v in tabs.values()) / len(tabs)
        se = math.sqrt(sum(((v["ci95"][1] - v["ci95"][0]) / 3.92) ** 2 for v in tabs.values())) / len(tabs)
        summary[name] = {"per_table": tabs, "pooled": {"mean": m, "ci95": [m - 1.96 * se, m + 1.96 * se]}}
        print(name, "pooled", round(m, 1), [round(m - 1.96 * se, 1), round(m + 1.96 * se, 1)])
    json.dump({"status": "EXPLORATORY: dev seeds 446-447", "rows": res, "summary": summary}, open(out, "w"), indent=1)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "collect":
        collect(int(sys.argv[2]), sys.argv[3])
    elif cmd == "fit":
        fit(sys.argv[2], sys.argv[3])
    else:
        match(sys.argv[2])
