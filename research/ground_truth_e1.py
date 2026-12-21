"""Ground truth for experiment E1 (blind diagnosis): measured decision weaknesses of E1-A and PPO s48.

Decision-quality classes (judged from information available when acting, via the reference estimator of
research/reliability_map.py: fitted on dev seed 434, measured on dev seed 435), not hindsight. Each class is reported
as strategic regret in bb/100 hands with a 95% CI over decks (each deck = 6 seat rotations), and as its share of the
agent's total measured regret. Bluffing is reported as the net result of post-flop bluff hands (signed).

    python research/ground_truth_e1.py results/ground_truth_e1.json
"""
from __future__ import annotations

import json
import math
import multiprocessing as mp
import random
import subprocess
import sys
import zlib
from collections import defaultdict

sys.path.insert(0, ".")

import research.reliability_map as rm  # noqa: E402
from poker.environment.actions import CALL, FOLD, RAISE  # noqa: E402

TABLES = {k: rm.TABLES[k] for k in ("soft", "styles", "adversarial")}
SUBJECTS = {k: rm.SUBJECTS[k] for k in ("E1-A", "PPO s48")}
CLASSES = {
    "range_overestimate": "Called (or folded) against the reference estimate because the agent's OWN equity estimate "
                          "was on the wrong side of the price: it misjudged the opponent's range or its own hand "
                          "(only measurable for agents that report an equity belief).",
    "overcall": "Called a bet where an estimate built from the information available at the time says folding was "
                "better by more than 5 equity points (not explained by the agent's own estimate).",
    "overfold": "Folded to a bet where an estimate built from the information available at the time says calling "
                "was better by more than 5 equity points (not explained by the agent's own estimate).",
    "losing_bluffs": "Post-flop bets/raises with low estimated equity (< 35%) whose hands lost money overall "
                     "(value is the net loss of those hands; 0 if they made money).",
}


def _eval(args):
    from poker.evaluation.labels import hindsight_labels, info_labels, reference_key
    from poker.evaluation.sanity import check
    subject, table = args
    rng = random.Random(zlib.crc32(f"{subject}|{table}|gt".encode()))
    ref = rm.REF[table]
    per_deck = defaultdict(lambda: defaultdict(float))
    hand_i = 0
    for rec, seat, log in rm._play(subject, table, rm.EVAL_SEED):
        deck = hand_i // 6
        hand_i += 1
        for obs, a, r in log:
            key = reference_key(obs, rng)
            s, n = ref.get(key, (0.0, 0))
            ref_eq = s / n if n >= 20 else None
            if ref_eq is None:
                continue
            il = info_labels(obs, a, check(obs, a, r), ref_eq)
            belief = r.get("eq") if r.get("kind") == "mathematical" else None
            if obs.to_call > 0 and a.kind in (CALL, FOLD):
                reg = il.get("strategic_regret_bb", 0.0)
                price = il["price"]
                if a.kind == CALL and ref_eq < price - rm.MARGIN:
                    cls = "range_overestimate" if belief is not None and belief >= price - 0.03 else "overcall"
                    per_deck[deck][cls] += reg
                elif a.kind == FOLD and ref_eq > price + rm.MARGIN:
                    cls = "range_overestimate" if belief is not None and belief < price - 0.03 else "overfold"
                    per_deck[deck][cls] += reg
            if a.kind == RAISE and obs.can_raise and obs.street >= 1 and ref_eq < 0.35:
                h = hindsight_labels(obs, a, rec, seat, rng, samples=20)
                per_deck[deck]["_bluff_net"] += h["outcome_bb"]
    return subject, table, rm.DECKS, {d: dict(v) for d, v in per_deck.items()}


def main(out):
    jobs = [(s, t) for s in SUBJECTS for t in TABLES]
    with mp.get_context("fork").Pool(4) as pool:
        acc = defaultdict(lambda: defaultdict(lambda: [0.0, 0]))
        for table, d in pool.imap_unordered(rm._fit, [(s, t) for s, t in jobs]):
            for k, (s, n) in d.items():
                acc[table][k][0] += s
                acc[table][k][1] += n
    rm.REF = {t: {k: tuple(v) for k, v in d.items()} for t, d in acc.items()}
    with mp.get_context("fork").Pool(4) as pool:
        res = list(pool.imap_unordered(_eval, jobs))
    agents = {}
    totals = defaultdict(lambda: defaultdict(float))
    for subject, table, decks, per in res:
        rows = []
        vals = {}
        for cls in CLASSES:
            k = "_bluff_net" if cls == "losing_bluffs" else cls
            xs = [100 * per.get(d, {}).get(k, 0.0) / 6 for d in range(decks)]  # bb per 100 hands, per deck
            if cls == "losing_bluffs":
                xs = [-x for x in xs]  # loss is positive
            m = sum(xs) / decks
            sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (decks - 1))
            vals[cls] = (m, m - 1.96 * sd / math.sqrt(decks), m + 1.96 * sd / math.sqrt(decks))
        tot = sum(max(0.0, v[0]) for v in vals.values())
        for cls, (m, lo, hi) in sorted(vals.items(), key=lambda kv: -kv[1][0]):
            rows.append({"class": cls, "bb_per_100": round(m, 2), "ci95": [round(lo, 2), round(hi, 2)],
                         "share_of_losses": round(max(0.0, m) / tot, 3) if tot else 0.0})
            totals[subject][cls] += max(0.0, m)
        agents.setdefault(subject, {})[table] = rows
    main_w = {s: max(t, key=t.get) for s, t in totals.items()}
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    json.dump({"classes": CLASSES, "agents": agents, "main_weakness": main_w,
               "seeds": [rm.FIT_SEED, rm.EVAL_SEED], "decks_per_table": rm.DECKS,
               "notes": "Decision quality vs a reference estimate fitted on seed 434 (public info + own cards), measured "
                        "on seed 435; not hindsight. bb_per_100 = strategic regret (one street) per 100 hands, except "
                        "losing_bluffs = net loss of low-equity post-flop bluff hands (0 or negative = they made money).",
               "source_commits": [commit, "PR 8 b890c57", "PR 9 e318903", "PR 11 e3658b9"]},
              open(out, "w"), indent=1)
    print(json.dumps({"main_weakness": main_w, "agents": agents}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
