"""Decision counterfactual replay (EXPLORATORY, dev seed 436): vary ONLY the opponent-range input, re-run the same
decision with the same random draw, and check whether the policy responds in the right direction.

This is a decision counterfactual (what would the policy choose with different information), not an outcome
counterfactual (what would have happened): opponents' later behaviour is never simulated.

E1-A:    its estimated opponent ranges (preflop widths) are scaled x0.5 (tighter = stronger hands) and x2 (wider).
         Expected: believed equity falls with tighter ranges, and the action is never more aggressive vs tighter
         ranges than vs wider ones (fold < call < raise, raises by size).
PPO s48: its opponent features are set to a tight profile (VPIP .15, PFR .10, aggression .3) or a loose one (VPIP .60,
         PFR .35, aggression .7). Expected facing a bet: P(continue) higher vs loose. Separately, fold-to-bet is set to
         .2 vs .7 in spots where it can bet first post-flop: P(bet) should be higher vs opponents who fold more.

Each variant is run on a deep copy of the agent taken just before the real decision, with the rng reseeded
identically, so the only difference is the changed input.

    python research/counterfactual_replay.py results/counterfactual_replay.json
"""
from __future__ import annotations

import copy
import json
import multiprocessing as mp
import os
import random
import statistics
import sys

sys.path.insert(0, ".")

from poker.environment.actions import CALL, FOLD, RAISE  # noqa: E402

SEED = 436
DECKS = int(os.environ.get("CF_DECKS", 150))
TABLES = {
    "soft": ["random", "station", "tight", "aggressive", "balanced"],
    "styles": ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"],
    "5xE1-A": ["mathematical"] * 5,
}
SUBJECTS = {"E1-A": "mathematical", "PPO s48": "neural:training/checkpoints/ppo_s48.npz"}
TIGHT = {"opp_vpip_mean": 0.15, "opp_pfr_mean": 0.10, "opp_agg_mean": 0.3}
LOOSE = {"opp_vpip_mean": 0.60, "opp_pfr_mean": 0.35, "opp_agg_mean": 0.7}


def rank(a, obs):
    if a.kind == FOLD and obs.can_fold:
        return 0.0
    if a.kind == RAISE and obs.can_raise:
        return 2.0 + min(max(a.amount, obs.min_raise_to), obs.max_raise_to) / max(1, obs.max_raise_to)
    return 1.0


def _e1a_variant(agent, obs, scale, state):
    c = copy.deepcopy(agent)
    c.rng.setstate(state)
    orig = c._ranges

    def scaled(o):
        w, k = orig(o)
        return [min(1.0, max(0.02, x * scale)) for x in w], k
    c._ranges = scaled
    a = c.act(obs)
    return a, c.last.get("eq")


def _ppo_probs(agent, obs, x):
    import numpy as np
    from poker.agents.neural import forward, legal_mask
    mask = legal_mask(obs)
    logits, _ = forward(agent.w, x[None])
    logits = np.where(mask, logits[0], -1e9)
    p = np.exp(logits - logits.max())
    return p / p.sum()


class Probe:
    def __init__(self, inner, kind):
        self.inner, self.kind, self.rows = inner, kind, []

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def act(self, obs):
        if self.kind == "E1-A" and obs.to_call > 0 and (obs.street >= 1 or any(e.kind == RAISE for e in obs.history)):
            st = self.inner.rng.getstate()
            base, eq0 = _e1a_variant(self.inner, obs, 1.0, st)
            tight, eqt = _e1a_variant(self.inner, obs, 0.5, st)
            wide, eqw = _e1a_variant(self.inner, obs, 2.0, st)
            self.rows.append({"street": obs.street, "eq": [eqt, eq0, eqw],
                              "rank": [rank(tight, obs), rank(base, obs), rank(wide, obs)]})
            self.inner.rng.setstate(st)
            a = self.inner.act(obs)
            self.rows[-1]["replay_exact"] = rank(a, obs) == rank(base, obs) and a == base
            return a
        a = self.inner.act(obs)
        if self.kind == "PPO s48":
            from poker.representation.features import NAMES
            x = self.inner.last_x.copy()
            p0 = _ppo_probs(self.inner, obs, x)
            row = {"street": obs.street, "facing": obs.to_call > 0, "eq_random": float(x[NAMES.index("equity_random")])}
            if obs.to_call > 0:
                pr = {}
                for name, prof in (("tight", TIGHT), ("loose", LOOSE)):
                    y = x.copy()
                    for k, v in prof.items():
                        y[NAMES.index(k)] = v
                    pr[name] = float(1 - _ppo_probs(self.inner, obs, y)[0])  # P(continue)
                row.update(p_continue=[pr["tight"], float(1 - p0[0]), pr["loose"]])
            elif obs.street >= 1 and obs.can_raise:
                pb = {}
                for name, v in (("low", 0.2), ("high", 0.7)):
                    y = x.copy()
                    y[NAMES.index("opp_fold_to_bet_mean")] = v
                    y[NAMES.index("opp_fold_to_bet_min")] = v
                    pb[name] = float(_ppo_probs(self.inner, obs, y)[2:].sum())  # P(bet/raise)
                row.update(p_bet=[pb["low"], float(p0[2:].sum()), pb["high"]])
            self.rows.append(row)
        return a


def _run(args):
    from poker.environment.game import play_hand
    from tournaments.opponents import make
    from tournaments.runner import deck_for
    from tournaments.seating import rotations
    subject, table = args
    probe = Probe(make(SUBJECTS[subject], SEED * 10), subject)
    agents = [probe] + [make(o, SEED * 10 + 1 + j) for j, o in enumerate(TABLES[table])]
    for k in range(DECKS):
        deck = deck_for(SEED, k)
        for r, rot in enumerate(rotations(6)):
            for i, ag in enumerate(agents):
                ag.rng.seed(SEED * 1_000_003 + k * 31 + i * 7 + r)
            play_hand([agents[a] for a in rot], deck, rng=random.Random(SEED + k * 6 + r))
    return subject, table, probe.rows


def _share(xs, f):
    return sum(1 for x in xs if f(x)) / len(xs) if xs else None


def summarise(subject, rows):
    if subject == "E1-A":
        eq_ok = _share(rows, lambda r: r["eq"][0] <= r["eq"][1] + 0.02 and r["eq"][1] <= r["eq"][2] + 0.02)  # MC noise tolerance
        act_ok = _share(rows, lambda r: r["rank"][0] <= r["rank"][1] <= r["rank"][2])
        changed = [r for r in rows if len(set(r["rank"])) > 1]
        return {"states": len(rows), "base_replay_identical_to_real": _share(rows, lambda r: r["replay_exact"]),
                "equity_monotone": eq_ok, "action_monotone": act_ok,
                "action_changes": len(changed) / len(rows) if rows else None,
                "action_wrong_direction": _share(rows, lambda r: r["rank"][0] > r["rank"][2]),
                "mean_eq_tight_base_wide": [statistics.fmean(r["eq"][i] for r in rows) for i in range(3)],
                "by_street_action_changes": {s: _share([r for r in rows if r["street"] == s],
                                                       lambda r: len(set(r["rank"])) > 1)
                                             for s in range(4) if any(r["street"] == s for r in rows)}}
    face = [r for r in rows if "p_continue" in r]
    bet = [r for r in rows if "p_bet" in r]
    lowe = [r for r in bet if r["eq_random"] < 0.35]
    d = lambda rs, k: [r[k][2] - r[k][0] for r in rs]
    return {"facing_states": len(face),
            "p_continue_tight_base_loose": [statistics.fmean(r["p_continue"][i] for r in face) for i in range(3)],
            "loose_minus_tight": statistics.fmean(d(face, "p_continue")),
            "share_right_direction(>+0.01)": _share(d(face, "p_continue"), lambda x: x > 0.01),
            "share_wrong_direction(<-0.01)": _share(d(face, "p_continue"), lambda x: x < -0.01),
            "bet_states": len(bet),
            "p_bet_foldlow_base_foldhigh": [statistics.fmean(r["p_bet"][i] for r in bet) for i in range(3)],
            "foldhigh_minus_foldlow": statistics.fmean(d(bet, "p_bet")),
            "share_right_direction_bet(>+0.01)": _share(d(bet, "p_bet"), lambda x: x > 0.01),
            "share_wrong_direction_bet(<-0.01)": _share(d(bet, "p_bet"), lambda x: x < -0.01),
            "low_equity_bet_states": len(lowe),
            "low_equity_foldhigh_minus_foldlow": statistics.fmean(d(lowe, "p_bet")) if lowe else None}


def main(out):
    jobs = [(s, t) for s in SUBJECTS for t in TABLES]
    with mp.get_context("fork").Pool(4) as pool:
        res = list(pool.imap_unordered(_run, jobs))
    summary = {}
    for s, t, rows in res:
        summary.setdefault(s, {})[t] = summarise(s, rows)
    json.dump({"status": "EXPLORATORY: dev seed 436, decision counterfactuals only", "decks": DECKS,
               "summary": summary}, open(out, "w"), indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
