"""E1-A post-flop range narrowing: why is its believed equity too high, and which narrowing model is calibrated?
(EXPLORATORY, dev seeds 437 = fit, 438 = check.)

Records every E1-A post-flop decision facing a bet (its estimated preflop widths, each live opponent's post-flop
raises/calls and aggression estimate, the oracle equity against the hands actually held), then recomputes E1-A's
equity offline under alternative narrowing models with the same inputs:

  threshold "random"  (current) keep the top `keep` share of RANDOM hands on this board, then reject-sample the
                      preflop range against it (30 tries, then the last draw is accepted)
  threshold "range"   keep the top `keep` share of the opponent's OWN preflop range on this board
  narrow              E1-A's mixing weight between no narrowing (0) and full narrowing (1); default 0.5
  call_keep           share kept per post-flop call (default 0.75)
  tries               rejection-sampling attempts before giving up

Score = calibration error: mean |realised - believed| over belief deciles (weighted by count), plus mean bias.

    python research/e1a_narrowing.py collect 437 results/e1a_narrowing_fit.pkl
    python research/e1a_narrowing.py collect 438 results/e1a_narrowing_check.pkl
    python research/e1a_narrowing.py score results/e1a_narrowing_fit.pkl results/e1a_narrowing_check.pkl out.json
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import pickle
import random
import statistics
import sys
import zlib
from collections import defaultdict

sys.path.insert(0, ".")

from poker.strategy.ranges import ID, DECK, ev, sample_from_range  # noqa: E402

TABLES = {
    "soft": ["random", "station", "tight", "aggressive", "balanced"],
    "styles": ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"],
    "adversarial": ["baitswitch", "baitswitch", "showbluffer", "showbluffer", "balanced"],
    "5xE1-A": ["mathematical"] * 5,
}
DECKS = int(os.environ.get("NW_DECKS", 400))
SAMPLES = 300
GRID = os.environ.get("NW_GRID") == "1"
CONFIGS = {
    "A current": dict(mode="random", narrow=0.5, call_keep=0.75, tries=30),
    "B narrow 1": dict(mode="random", narrow=1.0, call_keep=0.75, tries=30),
    "C range-cond": dict(mode="range", narrow=0.5, call_keep=0.75, tries=30),
    "D range-cond narrow 1": dict(mode="range", narrow=1.0, call_keep=0.75, tries=30),
    "E range-cond narrow 1 call .6": dict(mode="range", narrow=1.0, call_keep=0.6, tries=30),
    "F range-cond narrow 1 tries 200": dict(mode="range", narrow=1.0, call_keep=0.75, tries=200),
    "G random narrow 1 tries 200": dict(mode="random", narrow=1.0, call_keep=0.75, tries=200),
}
if GRID:
    CONFIGS = {f"{m} n{n} c{c} r{r}": dict(mode=m, narrow=n, call_keep=c, tries=60, raise_scale=r)
               for m in ("random", "range") for n in (1.0,) for c in (0.75, 0.5, 0.35) for r in (1.0, 0.6, 0.35)}


class Rec:
    def __init__(self, inner):
        self.inner, self.rows = inner, []
        self.cur = []

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def new_hand(self, seat, n):
        self.cur = []
        self.inner.new_hand(seat, n)

    def act(self, obs):
        a = self.inner.act(obs)
        if obs.street >= 1 and obs.to_call > 0:
            widths, _ = self.inner._ranges(obs)
            opps = []
            for s in range(obs.n_players):
                if s == obs.seat or not obs.active[s]:
                    continue
                agg = self.inner.model.get(obs.players[s]).est("agg")
                r = sum(1 for e in obs.history if e.street >= 1 and e.seat == s and e.kind == "r")
                c = sum(1 for e in obs.history if e.street >= 1 and e.seat == s and e.kind == "c" and e.to_call > 0)
                opps.append((s, agg, r, c))
            self.cur.append({"hole": list(obs.hole), "board": list(obs.board), "street": obs.street,
                             "widths": widths, "opps": opps, "belief": self.inner.last.get("eq"),
                             "price": obs.to_call / (obs.pot + obs.to_call), "action": a.kind, "seat": obs.seat})
        return a

    def end_hand(self, result):
        self.inner.end_hand(result)


def _collect(args):
    from poker.environment.game import play_hand
    from poker.strategy.equity import showdown_equity
    from tournaments.opponents import make
    from tournaments.runner import deck_for
    from tournaments.seating import rotations
    table, seed = args
    rng = random.Random(zlib.crc32(f"{table}|{seed}".encode()))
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
                holes = [rec.hole[s] if s == d["seat"] or s in [o[0] for o in d["opps"]] else None
                         for s in range(6)]
                d["oracle"] = showdown_equity(holes, d["board"], 200, rng)[d["seat"]]
                d["table"] = table
                d["opp_holes"] = [rec.hole[o[0]] for o in d["opps"]]
                rows.append(d)
    return rows


def _keep(agg, r, c, cfg):
    keep = 1.0
    for _ in range(r):
        keep *= min(0.8, max(0.3, 0.30 + 0.5 * agg)) * cfg.get("raise_scale", 1.0)
    for _ in range(c):
        keep *= cfg["call_keep"]
    keep = 1.0 - cfg["narrow"] * (1.0 - keep)
    return max(0.05, keep)


def _threshold(board_i, keep, width, dead, rng, mode, n=120):
    live = [c for c in DECK if c not in dead]
    if mode == "random":
        scores = sorted(ev(board_i + [ID[c] for c in rng.sample(live, 2)]) for _ in range(n))
    else:
        scores = sorted(ev(board_i + [ID[c] for c in sample_from_range(width, dead, rng)]) for _ in range(n))
    return scores[min(n - 1, max(0, int(keep * n) - 1))]


def equity(d, cfg, rng):
    hole, board, widths = d["hole"], d["board"], d["widths"]
    keeps = [_keep(agg, r, c, cfg) for _, agg, r, c in d["opps"]]
    board_i, hole_i = [ID[c] for c in board], [ID[c] for c in hole]
    base_dead = set(hole) | set(board)
    th = [_threshold(board_i, k, w, base_dead, rng, cfg["mode"]) if k < 0.999 else None
          for k, w in zip(keeps, widths)]
    need = 5 - len(board)
    total = 0.0
    for _ in range(SAMPLES):
        dead = set(base_dead)
        opp = []
        for w, t in zip(widths, th):
            h = sample_from_range(w, dead, rng)
            if t is not None:
                for _ in range(cfg["tries"]):
                    if ev(board_i + [ID[h[0]], ID[h[1]]]) <= t:
                        break
                    h = sample_from_range(w, dead, rng)
            dead.update(h)
            opp.append(h)
        live = [ID[c] for c in DECK if c not in dead]
        full = board_i + (rng.sample(live, need) if need else [])
        mine = ev(full + hole_i)
        ties, lost = 1, False
        for h in opp:
            s = ev(full + [ID[h[0]], ID[h[1]]])
            if s < mine:
                lost = True
                break
            if s == mine:
                ties += 1
        if not lost:
            total += 1.0 / ties
    return total / SAMPLES


def _score_chunk(args):
    rows, name = args
    rng = random.Random(zlib.crc32(name.encode()))
    return name, [equity(d, CONFIGS[name], rng) for d in rows]


def _calib(beliefs, oracle):
    bins = defaultdict(list)
    for b, o in zip(beliefs, oracle):
        bins[min(9, int(b * 10))].append(o - b)
    n = len(beliefs)
    return {"bias": statistics.fmean(b - o for b, o in zip(beliefs, oracle)),
            "calibration_error": sum(abs(statistics.fmean(v)) * len(v) for v in bins.values()) / n,
            "high_belief_bias(>=0.5)": statistics.fmean([b - o for b, o in zip(beliefs, oracle) if b >= 0.5] or [0])}


def score(paths, out):
    report = {}
    for path in paths:
        rows = pickle.load(open(path, "rb"))
        jobs = []
        for name in CONFIGS:
            for i in range(0, len(rows), 200):
                jobs.append((rows[i:i + 200], name))
        res = defaultdict(list)
        with mp.get_context("fork").Pool(4) as pool:
            # keep chunk order per config
            for name, eqs in pool.imap(_score_chunk, jobs):
                res[name].extend(eqs)
        rep = {"n": len(rows), "recorded_belief": _calib([d["belief"] for d in rows], [d["oracle"] for d in rows])}
        for name, eqs in res.items():
            o = [d["oracle"] for d in rows]
            r = {"all": _calib(eqs, o)}
            for t in TABLES:
                idx = [i for i, d in enumerate(rows) if d["table"] == t]
                if idx:
                    r[t] = _calib([eqs[i] for i in idx], [o[i] for i in idx])
            for st in (1, 2, 3):
                idx = [i for i, d in enumerate(rows) if d["street"] == st]
                if idx:
                    r[f"street{st}"] = _calib([eqs[i] for i in idx], [o[i] for i in idx])
            # decisions that would flip (call <-> fold) against the price with E1-A's call margin
            flips = sum(1 for e, d in zip(eqs, rows) if (e >= d["price"] - 0.03) != (d["action"] != "f"))
            r["call_fold_disagreements_with_actual_action"] = flips
            rep[name] = r
        report[os.path.basename(path)] = rep
        print(path, len(rows), flush=True)
        for name in CONFIGS:
            a = rep[name]["all"]
            print(f"  {name:32} bias {a['bias']:+.3f} calib_err {a['calibration_error']:.3f} "
                  f"high {a['high_belief_bias(>=0.5)']:+.3f}", flush=True)
    json.dump({"status": "EXPLORATORY: dev seeds 437 fit / 438 check", "configs": CONFIGS, "report": report},
              open(out, "w"), indent=1)


def collect(seed, out):
    with mp.get_context("fork").Pool(4) as pool:
        rows = [r for rs in pool.imap_unordered(_collect, [(t, seed) for t in TABLES]) for r in rs]
    pickle.dump(rows, open(out, "wb"))
    print("collected", len(rows))


if __name__ == "__main__":
    if sys.argv[1] == "collect":
        collect(int(sys.argv[2]), sys.argv[3])
    else:
        score(sys.argv[2:-1], sys.argv[-1])
