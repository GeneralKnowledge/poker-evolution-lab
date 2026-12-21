"""Decision-reliability map (EXPLORATORY, dev seeds): where do decisions go wrong, and why?

Phase A (seed 434) fits a reference estimator per table: mean oracle equity for each public-information key
(street, opponents in hand, facing size, equity-vs-random decile). Phase B (seed 435, never used for fitting)
labels every subject decision with the four separate labels (poker/evaluation/labels.py), runs the sanity checker
with decision receipts, and reports:

  checker      issue rates per agent (every flagged decision keeps its receipt; samples saved)
  calibration  E1-A's believed equity vs the realised equity against the hands actually held (unbiased on
               average: the held hands are a draw from the true ranges), by table and street
  calls/folds  how often the reference estimate disagrees with the action, the strategic regret it costs, and the
               2x2 split against hindsight (so losing-but-reasonable calls are counted separately)
  bluffs       post-flop raises with reference equity < 0.35 (preflop opens are excluded: equity against
               several random hands is low even for strong starting hands): immediate fold-out rate vs the
               break-even fold rate, and the net result of those hands (bluffs that are called can still win)
  router       the same measures split by which constituent policy chose the action

    python research/reliability_map.py results/reliability_map.json
"""
from __future__ import annotations

import json
import multiprocessing as mp
import os
import random
import statistics
import sys
import zlib
from collections import Counter, defaultdict

sys.path.insert(0, ".")

from poker.environment.actions import CALL, FOLD, RAISE  # noqa: E402

SUBJECTS = {"E1-A": "mathematical", "PPO s48": "neural:training/checkpoints/ppo_s48.npz",
            "router": "fallback:8090,router,results/fallback_router.json"}
TABLES = {
    "soft": ["random", "station", "tight", "aggressive", "balanced"],
    "styles": ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"],
    "adversarial": ["baitswitch", "baitswitch", "showbluffer", "showbluffer", "balanced"],
    "5xE1-A": ["mathematical"] * 5,
}
FIT_SEED, EVAL_SEED = 434, 435
DECKS = int(os.environ.get("RM_DECKS", 500))
MARGIN = 0.05
REF = {}


class Rec:
    def __init__(self, inner):
        self.inner, self.log = inner, []

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def new_hand(self, seat, n):
        self.log = []
        self.inner.new_hand(seat, n)

    def act(self, obs):
        from poker.evaluation.receipts import receipt
        a = self.inner.act(obs)
        self.log.append((obs, a, receipt(self, obs)))
        return a

    def end_hand(self, result):
        self.inner.end_hand(result)


def _play(subject, table, seed):
    from poker.environment.game import play_hand
    from tournaments.opponents import make
    from tournaments.runner import deck_for
    from tournaments.seating import rotations
    subj = Rec(make(SUBJECTS[subject], seed * 10))
    agents = [subj] + [make(o, seed * 10 + 1 + j) for j, o in enumerate(TABLES[table])]
    for k in range(DECKS):
        deck = deck_for(seed, k)
        for r, rot in enumerate(rotations(6)):
            for i, ag in enumerate(agents):
                ag.rng.seed(seed * 1_000_003 + k * 31 + i * 7 + r)
            rec = play_hand([agents[a] for a in rot], deck, allin_samples=100, rng=random.Random(seed + k * 6 + r))
            yield rec, rot.index(0), list(subj.log)


def _fit(args):
    from poker.evaluation.labels import hindsight_labels, reference_key
    subject, table = args
    rng = random.Random(zlib.crc32(f"{subject}|{table}|fit".encode()))
    acc = defaultdict(lambda: [0.0, 0])
    for rec, seat, log in _play(subject, table, FIT_SEED):
        for obs, a, r in log:
            key = reference_key(obs, rng)
            h = hindsight_labels(obs, a, rec, seat, rng, samples=100)
            acc[key][0] += h["oracle_eq"]
            acc[key][1] += 1
    return table, {k: v for k, v in acc.items()}


def _after_raise(rec, seat, obs):
    """Did every opponent fold to this raise before anyone called or re-raised?"""
    hist = rec.history
    i0 = next(j for j, e in enumerate(hist) if e.street == obs.street and e.seat == seat and e.kind == RAISE
              and e.pot_before == obs.pot)
    nxt = []
    for e in hist[i0 + 1:]:
        if e.street != obs.street or e.seat == seat:
            break
        nxt.append(e.kind)
    return bool(nxt) and all(k == FOLD for k in nxt) and sum(obs.active) - 1 == len(nxt)


def _eval(args):
    from poker.evaluation.labels import hindsight_labels, info_labels, reference_key
    from poker.evaluation.sanity import check
    subject, table = args
    rng = random.Random(zlib.crc32(f"{subject}|{table}|eval".encode()))
    ref = REF[table]
    out = {"subject": subject, "table": table, "decisions": 0, "hands": 0, "issues": Counter(), "receipts": {},
           "calib": [], "facing": [], "bluffs": []}
    for rec, seat, log in _play(subject, table, EVAL_SEED):
        out["hands"] += 1
        for obs, a, r in log:
            out["decisions"] += 1
            issues = check(obs, a, r, total_chips=6 * 10000)
            for i in issues:
                k = f"{i.check}/{i.severity}"
                out["issues"][k] += 1
                if len(out["receipts"].setdefault(k, [])) < 5:
                    out["receipts"][k].append({"detail": i.detail, "explanation": i.explanation, "receipt": r,
                                               "action": [a.kind, a.amount]})
            key = reference_key(obs, rng)
            s, n = ref.get(key, (0.0, 0))
            ref_eq = s / n if n >= 20 else None
            il = info_labels(obs, a, issues, ref_eq)
            h = hindsight_labels(obs, a, rec, seat, rng, samples=100)
            choice = r.get("choice")
            belief = r.get("eq") if r.get("kind") == "mathematical" else \
                (r.get("fallback") or {}).get("eq") if choice == "ex" else None
            if belief is not None and obs.to_call > 0:
                out["calib"].append((obs.street, belief, h["oracle_eq"], choice))
            if obs.to_call > 0 and a.kind in (CALL, FOLD) and ref_eq is not None:
                out["facing"].append((a.kind, il["price"], ref_eq, il.get("strategic_regret_bb", 0.0),
                                      h["hindsight_other_action_better"], h["outcome_bb"], choice))
            if a.kind == RAISE and obs.can_raise and obs.street >= 1 and ref_eq is not None and ref_eq < 0.35:
                to = min(max(a.amount, obs.min_raise_to), obs.my_bet + obs.my_stack)
                risk = to - obs.my_bet
                out["bluffs"].append((_after_raise(rec, seat, obs), risk / (risk + obs.pot), h["outcome_bb"], choice))
    out["issues"] = dict(out["issues"])
    return out


def _mean(xs):
    return statistics.fmean(xs) if xs else None


def summarise(rows):
    S = {}
    for r in rows:
        s = S.setdefault(r["subject"], {"checker": Counter(), "decisions": 0, "receipts": {}, "tables": {}})
        s["decisions"] += r["decisions"]
        s["checker"].update(r["issues"])
        for k, v in r["receipts"].items():
            s["receipts"].setdefault(k, []).extend(v[: 5 - len(s["receipts"].get(k, []))])
        t = {}
        cal = r["calib"]
        if cal:
            bins = defaultdict(list)
            for st, b, o, _ in cal:
                bins[min(9, int(b * 10))].append(o - b)
            t["calibration"] = {"n": len(cal), "mean_belief": _mean([b for _, b, _, _ in cal]),
                                "mean_realised": _mean([o for _, _, o, _ in cal]),
                                "bias_belief_minus_realised": _mean([b - o for _, b, o, _ in cal]),
                                "by_street_bias": {st: _mean([b - o for s2, b, o, _ in cal if s2 == st])
                                                   for st in range(4) if any(s2 == st for s2, *_ in cal)},
                                "by_belief_decile_realised_minus_belief": {f"{k / 10:.1f}": [_mean(v), len(v)]
                                                                           for k, v in sorted(bins.items())}}
        fa = r["facing"]
        if fa:
            hands = r["hands"]
            calls = [x for x in fa if x[0] == CALL]
            folds = [x for x in fa if x[0] == FOLD]
            bad_calls = [x for x in calls if x[2] < x[1] - MARGIN]
            bad_folds = [x for x in folds if x[2] > x[1] + MARGIN]
            t["facing_bet"] = {
                "calls": len(calls), "folds": len(folds),
                "calls_reference_says_fold": len(bad_calls), "folds_reference_says_call": len(bad_folds),
                "regret_bb_per_100_hands_calls": 100 * sum(x[3] for x in calls) / hands,
                "regret_bb_per_100_hands_folds": 100 * sum(x[3] for x in folds) / hands,
                "calls_2x2": {"reference_bad_hindsight_bad": sum(1 for x in calls if x[2] < x[1] - MARGIN and x[4]),
                              "reference_bad_hindsight_ok": sum(1 for x in calls if x[2] < x[1] - MARGIN and not x[4]),
                              "reference_ok_hindsight_bad": sum(1 for x in calls if x[2] >= x[1] - MARGIN and x[4]),
                              "reference_ok_hindsight_ok": sum(1 for x in calls if x[2] >= x[1] - MARGIN
                                                               and not x[4])}}
        bl = r["bluffs"]
        if bl:
            t["bluffs"] = {"n": len(bl), "per_100_hands": 100 * len(bl) / r["hands"],
                           "fold_out_rate": _mean([float(x[0]) for x in bl]),
                           "breakeven_fold_rate": _mean([x[1] for x in bl]),
                           "net_bb_per_bluff_hand": _mean([x[2] for x in bl])}
        if r["subject"] == "router":
            split = {}
            for ch in ("ex", "bp"):
                f = [x for x in fa if x[6] == ch]
                hands = r["hands"]
                split[ch] = {"facing_decisions": len(f),
                             "regret_bb_per_100_hands": 100 * sum(x[3] for x in f) / hands,
                             "calls_reference_says_fold": sum(1 for x in f if x[0] == CALL and x[2] < x[1] - MARGIN),
                             "bluffs": len([x for x in bl if x[3] == ch]),
                             "bluff_fold_out_rate": _mean([float(x[0]) for x in bl if x[3] == ch])}
            t["by_constituent"] = split
        s["tables"][r["table"]] = t
    for s in S.values():
        n = s["decisions"]
        s["checker_per_1000"] = {k: 1000 * v / n for k, v in s.pop("checker").most_common()}
    return S


def main(out):
    global REF
    jobs = [(s, t) for s in SUBJECTS for t in TABLES]
    with mp.get_context("fork").Pool(4) as pool:
        acc = defaultdict(lambda: defaultdict(lambda: [0.0, 0]))
        for table, d in pool.imap_unordered(_fit, jobs):
            for k, (s, n) in d.items():
                acc[table][k][0] += s
                acc[table][k][1] += n
    REF = {t: {k: tuple(v) for k, v in d.items()} for t, d in acc.items()}
    print("reference fitted:", {t: len(d) for t, d in REF.items()}, flush=True)
    with mp.get_context("fork").Pool(4) as pool:
        rows = list(pool.imap_unordered(_eval, jobs))
    S = summarise(rows)
    json.dump({"status": "EXPLORATORY: dev seeds 434 (fit) / 435 (eval)", "decks": DECKS, "margin": MARGIN,
               "summary": S}, open(out, "w"), indent=1, default=str)
    for subj, s in S.items():
        print(subj, s["decisions"], {k: round(v, 2) for k, v in s["checker_per_1000"].items()})
        for t, v in s["tables"].items():
            c = v.get("calibration", {})
            f = v.get("facing_bet", {})
            b = v.get("bluffs", {})
            print(f"  {t:12} bias {c.get('bias_belief_minus_realised') or 0:+.3f} | call regret "
                  f"{f.get('regret_bb_per_100_hands_calls', 0):.1f} fold regret {f.get('regret_bb_per_100_hands_folds', 0):.1f}"
                  f" | bluffs {b.get('per_100_hands', 0):.1f}/100h foldout {b.get('fold_out_rate') or 0:.2f} "
                  f"vs breakeven {b.get('breakeven_fold_rate') or 0:.2f}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
