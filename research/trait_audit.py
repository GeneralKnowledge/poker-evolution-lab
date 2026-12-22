"""Trait observer audit (milestone 3, before any v2 design). Exploratory, dev seeds only.

Question: why does the v1 trait observer (research/m3_archetype_discovery.py) find traits so poorly (pooled
precision 0.40, one-session flag rates 16-50%)? Candidate causes, separated here on the SAME games:

  1. evidence    how many trigger situations a trait gets per session (the trait's own `_fire` calls) and how
                 often it actually fires: a ceiling no observer can beat
  2. visibility  FULL-INFORMATION signal (every player's own cards, from a tap on each agent; scoring only) vs
                 the v1 public signal: how much is lost because cards are only seen at showdown
  3. baseline    each signal judged against (a) the whole untraited population (v1), (b) the archetype's own
                 fixed twin (oracle style baseline): how much of the false flagging is style read as trait
  4. testing     false-flag rate per test at z >= 2 and the number of tests per player (multiple comparisons)
  5. overlap     cross-talk: how often a signal flags on profiles WITHOUT that trait (e.g. fear and fit-or-fold
                 both raise flop folds; chase and sunk cost both raise calls)

Full-information situations (cards known, engine's counterfactual NOT known, so twin = same situations):
  ace_attachment  pre-flop, facing a raise, non-premium ace              -> continue (call/raise)
  fit_or_fold     flop, facing a bet, high card only                      -> fold
  concealment     post-flop, no bet to face, two pair or better           -> check
  sunk_cost       facing a bet with >= 25% of start stack in, high card   -> call
  chase           facing a bet with a flush / open-ended draw             -> call
  good_fold       facing a bet >= 0.9 pot with exactly one pair           -> fold
State traits (tilt, fear, overconfidence) are public by construction (trigger = a visible loss / win); v1's
public window signals are reused for both arms.

    PYTHONPATH=. python research/trait_audit.py --seed 86 --blocks 10 --out results/trait_audit_86.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.agents import archetypes as AR  # noqa: E402
from poker.agents.base import Agent  # noqa: E402
from poker.reads.regime import made_class  # noqa: E402
from poker.strategy.cards import hand_class  # noqa: E402
from research import m3_archetype_discovery as D  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive, play_tournament  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402

CARD = ("ace_attachment", "fit_or_fold", "concealment", "sunk_cost", "chase", "good_fold")
STATE = ("tilt", "fear", "overconfidence")
PROFILES = list(AR.PROFILES)


class Tap(Agent):
    """Full-information decision log (the agent's own cards); scoring only, never seen by any player."""

    def __init__(self, inner):
        super().__init__(0)
        self.inner = inner
        self.full = {s: [0, 0] for s in CARD}
        self.start = None

    def act(self, obs):
        if obs.street == 0 and not any(e.seat == obs.seat for e in obs.history):
            self.start = obs.my_stack + obs.my_bet + (obs.blinds[obs.seat] if obs.blinds else 0)
        a = self.inner.act(obs)
        k = a.kind
        f = obs.to_call > 0
        sit = {}
        if obs.street == 0:
            if f and "A" in (obs.hole[0][0], obs.hole[1][0]) and hand_class(list(obs.hole)) not in D.PREMIUM \
                    and any(e.kind == "r" for e in obs.street_events()):
                sit["ace_attachment"] = k != "f"
        else:
            cls = made_class(obs.hole, obs.board)
            pot_before = obs.pot - obs.to_call
            if f:
                if obs.street == 1 and cls == "weak":
                    sit["fit_or_fold"] = k == "f"
                if cls == "weak" and (self.start or 1) - obs.my_stack - obs.my_bet >= 0.25 * (self.start or 1):
                    sit["sunk_cost"] = k != "f"
                if AR.has_draw(obs.hole, obs.board):
                    sit["chase"] = k != "f"
                if cls == "medium" and obs.to_call >= 0.9 * max(1, pot_before) and obs.can_fold:
                    sit["good_fold"] = k == "f"
            elif cls == "strong":
                sit["concealment"] = k == "c"
        for s, hit in sit.items():
            self.full[s][1] += 1
            self.full[s][0] += hit
        return a

    def new_hand(self, seat, n):
        super().new_hand(seat, n)
        self.inner.new_hand(seat, n)

    def end_hand(self, res):
        self.inner.end_hand(res)


class Rec(D.Recorder):
    """v1's Recorder did not pass new_hand on, so the wrapped agent kept seat 0 (harmless there: only the
    observer was wrapped). Every wrapped agent here gets its real seat."""

    def new_hand(self, seat, n):
        super().new_hand(seat, n)
        self.inner.new_hand(seat, n)


class Opp(AR.Archetype):
    """Archetype that also counts trigger situations (every `_fire` call), not only fires."""

    def _fire(self, trait, obs):
        self.opps[trait] = self.opps.get(trait, 0) + 1
        return super()._fire(trait, obs)


def one(job):
    profile, seed, t, preset = job
    cfg = PRESETS[preset]
    rows = []
    for r in range(cfg.entrants):
        lineup = ["e1b_hu", f"arch:{profile}", f"arch:{profile},off"] + D.COMPETENT
        agents = [make(s, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, s in enumerate(lineup)]
        arch = agents[1]
        arch.__class__ = Opp
        arch.opps = {}
        rec = Rec(agents[0])
        taps = [Tap(a) for a in agents[1:]]
        h = play_tournament([rec] + taps, seating_for(r, cfg.entrants), cfg, seed, t, r)
        names = h["names"]
        cnt = D.counts(rec.results, names[1:])
        fired = defaultdict(int)
        for _, tr, _ in arch.fired:
            fired[tr] += 1
        rows.append({"pub": [cnt[n] for n in names[1:]], "full": [tp.full for tp in taps],
                     "opps": dict(arch.opps), "fired": dict(fired), "hands": arch.hand_no})
    return profile, rows


def z_vs(h, n, base_h, base_n):
    if n < 5 or base_n < 5:
        return None
    return D.z_two((h, n), (base_h, base_n))


def flag(z, s):
    return None if z is None else z * D.DIRECTION[s] >= 2


def summarise(by):
    truth = {p: {t for t, v in AR.PROFILES[p][1].items() if v >= 0.3} for p in by}
    # population pool (twins + competent) per arm, all profiles, as v1 does
    pool = {arm: {s: [0, 0] for s in CARD} for arm in ("pub", "full")}
    for rows in by.values():
        for row in rows:
            for i in range(1, 5):
                for s in CARD:
                    for arm in pool:
                        x = row[arm][i][s]
                        pool[arm][s][0] += x[0]
                        pool[arm][s][1] += x[1]
    out = {"profiles": {}, "pool_rate": {arm: {s: round(h / max(1, n), 4) for s, (h, n) in v.items()}
                                         for arm, v in pool.items()}}
    # arms: pub_pop (v1), pub_twin, full_pop, full_twin
    rates = defaultdict(lambda: defaultdict(lambda: [0, 0]))  # (arm) -> (profile, signal) -> [flags, sessions]
    twin_ff = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    for p, rows in by.items():
        prof = {"truth": sorted(truth[p]), "hands": round(sum(r["hands"] for r in rows) / len(rows), 1),
                "opps_per_session": {}, "fires_per_session": {}, "n_per_session": {}}
        for s in CARD + STATE:
            prof["opps_per_session"][s] = round(sum(r["opps"].get(s, 0) for r in rows) / len(rows), 2)
            prof["fires_per_session"][s] = round(sum(r["fired"].get(s, 0) for r in rows) / len(rows), 2)
        for s in CARD:
            prof["n_per_session"][s] = {arm: round(sum(r[arm][0][s][1] for r in rows) / len(rows), 1)
                                        for arm in ("pub", "full")}
        for row in rows:
            for arm in ("pub", "full"):
                for s in CARD:
                    h, n = row[arm][0][s]
                    ph, pn = pool[arm][s]
                    th, tn = row[arm][1][s]
                    for base, zz in (("pop", z_vs(h, n, ph, pn)), ("twin", z_vs(h, n, th, tn))):
                        f = flag(zz, s)
                        if f is not None:
                            rates[f"{arm}_{base}"][(p, s)][0] += f
                            rates[f"{arm}_{base}"][(p, s)][1] += 1
                    ftw = flag(z_vs(th, tn, ph, pn), s)  # twin vs population: style read as trait
                    if ftw is not None:
                        twin_ff[arm][(p, s)][0] += ftw
                        twin_ff[arm][(p, s)][1] += 1
            for s in STATE:
                f = flag(D.z_two(row["pub"][0][s]["in"], row["pub"][0][s]["rest"]), s)
                if f is not None:
                    for arm in ("pub_pop", "pub_twin", "full_pop", "full_twin"):
                        rates[arm][(p, s)][0] += f
                        rates[arm][(p, s)][1] += 1
                ft = flag(D.z_two(row["pub"][1][s]["in"], row["pub"][1][s]["rest"]), s)
                if ft is not None:
                    for arm in ("pub", "full"):
                        twin_ff[arm][(p, s)][0] += ft
                        twin_ff[arm][(p, s)][1] += 1
        out["profiles"][p] = prof
    sig = CARD + STATE
    arms = {}
    for arm, d in rates.items():
        tp_rate, fp_rate = [], []
        per = {}
        for (p, s), (f, n) in d.items():
            per.setdefault(s, {})[p] = round(f / n, 3)
            (tp_rate if s in truth[p] else fp_rate).append(f / n)
        arms[arm] = {"one_session_detection": round(sum(tp_rate) / max(1, len(tp_rate)), 3),
                     "one_session_false_flag": round(sum(fp_rate) / max(1, len(fp_rate)), 3),
                     "per_signal_profile": per}
    out["arms"] = arms
    out["twin_false_flag"] = {arm: {s: round(sum(f for (p, ss), (f, n) in d.items() if ss == s) /
                                              max(1, sum(n for (p, ss), (f, n) in d.items() if ss == s)), 3)
                                    for s in sig} for arm, d in twin_ff.items()}
    # cross-talk: per signal, mean flag rate on profiles WITH the trait vs WITHOUT (full_twin arm = cleanest)
    ct = {}
    for arm in ("pub_pop", "full_twin"):
        ct[arm] = {}
        for s in sig:
            w = [v for p, v in arms[arm]["per_signal_profile"].get(s, {}).items() if s in truth[p]]
            wo = {p: v for p, v in arms[arm]["per_signal_profile"].get(s, {}).items() if s not in truth[p]}
            ct[arm][s] = {"with": round(sum(w) / max(1, len(w)), 3),
                          "worst_without": max(wo.items(), key=lambda kv: kv[1]) if wo else None}
    out["cross_talk"] = ct
    # evidence ceiling: one-session power if every trigger situation were seen, using the twin rate
    out["tests_per_player"] = len(sig)
    out["expected_false_flags_per_player_at_z2"] = round(len(sig) * 0.0228, 2)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=10)
    ap.add_argument("--preset", default="deep200")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    check_seed(a.seed)
    by = defaultdict(list)
    with Pool(a.workers) as p:
        for prof, rows in p.imap_unordered(one, [(pr, a.seed, t, a.preset) for pr in PROFILES
                                                 for t in range(a.blocks)]):
            by[prof] += rows
            print(prof, len(by[prof]), flush=True)
    res = {"seed": a.seed, "preset": a.preset, "blocks": a.blocks, **summarise(by)}
    json.dump(res, open(a.out, "w"), indent=1, default=str)
    for arm, v in res["arms"].items():
        print(arm, v["one_session_detection"], v["one_session_false_flag"])


if __name__ == "__main__":
    main()
