"""Loss-classification diagnostic (EXPLORATORY, dev seeds only).

Where do an agent's losses come from? Every decision of the subject is checked after the hand against an
evaluation-only oracle (all hole cards known). The oracle never reaches any agent: it is computed from the full
HandRecord after the hand is over.

Decision flags (a decision can carry several):
  implementation   the engine had to correct the choice: fold when checking was free, raise when raising was
                   closed, or a raise below the legal minimum
  fold_error       folded with oracle equity > pot odds + MARGIN against the hands actually still in
  call_error       called a bet with oracle equity < pot odds - MARGIN
  bluff_called     raised with oracle equity < 0.30 and was called by at least one player
  value_folded     raised with oracle equity > 0.70 and everyone folded at once (value left on the table;
                   flagged only when the raise was > 1.5x pot, i.e. sizing-driven)
  range_estimate   (agents that report an equity estimate, e.g. E1-A) a fold/call error where the agent's own
                   estimate sat on the other side of the price from the oracle: the error came from the range
                   estimate, not from the decision rule
  opponent_model   a decision justified by an opponent statistic (E1-A "villain folds to 3-bets") followed by the
                   opposite from that opponent

Caveats: the oracle is hindsight against the actual cards, one street at a time (no implied odds, no future
betting). A fold that is correct against a range can be a "fold_error" against the hand actually held, so these are
*candidate* mistakes, best compared between agents and tables, not read as absolute errors.

Because losses alone hide what a flag also wins (a bluff that is called loses, one that is not wins), the net
result of every flagged hand, won or lost, is reported too. Losing hands are attributed to the first flag of the subject's decisions in the order of FLAG_ORDER, else to
"no flag" (variance, coolers or mistakes these checks cannot see). Payoffs are all-in-adjusted.

    python research/loss_classify.py results/loss_classify.json
"""
from __future__ import annotations

import json
import multiprocessing as mp
import random
import sys
from collections import Counter, defaultdict

sys.path.insert(0, ".")

from poker.environment.actions import CALL, FOLD, RAISE  # noqa: E402

MARGIN = 0.10
SAMPLES = 150
FLAG_ORDER = ("implementation", "range_estimate", "opponent_model", "call_error", "fold_error", "bluff_called",
              "value_folded")
SUBJECTS = {"E1-A": "mathematical", "PPO s48": "neural:training/checkpoints/ppo_s48.npz",
            "router": "fallback:8090,router,results/fallback_router.json"}
TABLES = {
    "soft": ["random", "station", "tight", "aggressive", "balanced"],
    "styles": ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"],
    "adversarial": ["baitswitch", "baitswitch", "showbluffer", "showbluffer", "balanced"],
    "5xE1-A": ["mathematical"] * 5,
}
DEV_SEEDS = (430, 431)  # dev range; recorded in results for the seed audit
DECKS = int(__import__("os").environ.get("LC_DECKS", 200))


class Recorder:
    """Passes everything through to the wrapped agent and keeps (obs, intended action, agent info)."""

    def __init__(self, inner):
        self.inner, self.log = inner, []

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def new_hand(self, seat, n):
        self.log = []
        self.inner.new_hand(seat, n)

    def act(self, obs):
        a = self.inner.act(obs)
        info = dict(getattr(self.inner, "last", {}) or {})
        self.log.append((obs, a, info))
        return a

    def end_hand(self, result):
        self.inner.end_hand(result)


def _flags(rec, seat, log, rng):
    from poker.strategy.equity import showdown_equity
    out = []
    hist = rec.history
    for obs, a, info in log:
        f = set()
        price = obs.to_call / (obs.pot + obs.to_call) if obs.to_call else 0.0
        if (a.kind == FOLD and not obs.can_fold) or (a.kind == RAISE and not obs.can_raise) or \
                (a.kind == RAISE and obs.can_raise and a.amount < obs.min_raise_to and a.amount < obs.max_raise_to):
            f.add("implementation")
        holes = [rec.hole[i] if (obs.active[i]) else None for i in range(obs.n_players)]
        eq = showdown_equity(holes, obs.board, SAMPLES, rng)[seat]
        eff = a.kind
        if eff == FOLD and not obs.can_fold:
            eff = CALL
        if eff == RAISE and not obs.can_raise:
            eff = CALL
        own = info.get("eq")
        if eff == FOLD and eq > price + MARGIN:
            f.add("fold_error")
            if own is not None and own < price:
                f.add("range_estimate")
        if eff == CALL and obs.to_call > 0 and eq < price - MARGIN:
            f.add("call_error")
            if own is not None and own > price:
                f.add("range_estimate")
        if eff == RAISE:
            # what happened right after this raise on the same street
            i0 = next(j for j, e in enumerate(hist) if e.street == obs.street and e.seat == seat and
                      e.kind == RAISE and e.pot_before == obs.pot)
            after = [e for e in hist[i0 + 1:] if e.street == obs.street]
            called = any(e.kind in (CALL, RAISE) for e in after)
            if eq < 0.30 and called:
                f.add("bluff_called")
            size = (min(max(a.amount, obs.min_raise_to), obs.max_raise_to) - obs.my_bet) / max(1, obs.pot)
            if eq > 0.70 and not called and size > 1.5:
                f.add("value_folded")
            if "villain" in str(info.get("why", "")) and called:
                f.add("opponent_model")
        out.append({"street": obs.street, "eq": eq, "price": price, "own_eq": own, "kind": a.kind,
                    "flags": sorted(f)})
    return out


def _chunk(args):
    from tournaments.opponents import make
    from tournaments.runner import deck_for
    from tournaments.seating import rotations
    from poker.environment.game import play_hand
    subject, table, seed = args
    rng = random.Random(seed * 31 + 7)
    subj = Recorder(make(SUBJECTS[subject], seed * 10))
    opps = [make(o, seed * 10 + 1 + j) for j, o in enumerate(TABLES[table])]
    agents = [subj] + opps
    hands = 0
    loss_by = Counter()
    hands_by = Counter()
    flag_counts = Counter()
    decisions = 0
    total = 0.0
    lost = 0.0
    by_street = defaultdict(Counter)
    net_by_flag = Counter()   # net result of every hand (won or lost) that carries the flag
    hands_with_flag = Counter()
    for k in range(DECKS):
        deck = deck_for(seed, k)
        for r, rot in enumerate(rotations(6)):
            for i, ag in enumerate(agents):
                ag.rng.seed(seed * 1_000_003 + k * 31 + i * 7 + r)
            seat = rot.index(0)
            rec = play_hand([agents[a] for a in rot], deck, allin_samples=SAMPLES, rng=random.Random(seed + k * 6 + r))
            pay = rec.allin_adjusted()[seat] / 100.0  # in big blinds
            fl = _flags(rec, seat, subj.log, rng)
            hands += 1
            total += pay
            decisions += len(fl)
            for d in fl:
                for x in d["flags"]:
                    flag_counts[x] += 1
                    by_street[x][d["street"]] += 1
            for x in {x for d in fl for x in d["flags"]}:
                net_by_flag[x] += pay
                hands_with_flag[x] += 1
            if pay < 0:
                lost += -pay
                cls = next((x for x in FLAG_ORDER if any(x in d["flags"] for d in fl)), "no flag")
                loss_by[cls] += -pay
                hands_by[cls] += 1
    return {"subject": subject, "table": table, "seed": seed, "hands": hands, "decisions": decisions,
            "net_bb": total, "lost_bb": lost, "loss_by_class": dict(loss_by), "losing_hands_by_class": dict(hands_by),
            "flags": dict(flag_counts), "net_by_flag": dict(net_by_flag),
            "hands_with_flag": dict(hands_with_flag), "flags_by_street": {k: dict(v) for k, v in by_street.items()}}


def main(out_path):
    jobs = [(s, t, seed) for s in SUBJECTS for t in TABLES for seed in DEV_SEEDS]
    with mp.get_context("fork").Pool(4) as pool:
        rows = []
        for r in pool.imap_unordered(_chunk, jobs):
            rows.append(r)
            print(r["subject"], r["table"], r["seed"], f"net {100 * r['net_bb'] / r['hands']:+.1f} bb/100",
                  {k: round(100 * v / r["hands"], 1) for k, v in sorted(r["loss_by_class"].items())}, flush=True)
    summary = {}
    for s in SUBJECTS:
        for t in TABLES:
            rs = [r for r in rows if r["subject"] == s and r["table"] == t]
            h = sum(r["hands"] for r in rs)
            loss = Counter()
            flags = Counter()
            netf, hf = Counter(), Counter()
            for r in rs:
                loss.update(r["loss_by_class"])
                flags.update(r["flags"])
                netf.update(r["net_by_flag"])
                hf.update(r["hands_with_flag"])
            summary.setdefault(s, {})[t] = {
                "hands": h, "net_bb_per_100": 100 * sum(r["net_bb"] for r in rs) / h,
                "lost_bb_per_100": 100 * sum(r["lost_bb"] for r in rs) / h,
                "loss_bb_per_100_by_class": {k: 100 * v / h for k, v in loss.most_common()},
                "flags_per_100_hands": {k: 100 * v / h for k, v in flags.most_common()},
                "net_bb_per_100_in_flagged_hands": {k: 100 * netf[k] / h for k in hf},
                "net_bb_per_flagged_hand": {k: netf[k] / hf[k] for k in hf}}
    json.dump({"status": "EXPLORATORY: dev seeds, hindsight oracle (candidate mistakes)", "seeds": DEV_SEEDS,
               "decks": DECKS, "margin": MARGIN, "flag_order": FLAG_ORDER, "summary": summary, "rows": rows},
              open(out_path, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1])
