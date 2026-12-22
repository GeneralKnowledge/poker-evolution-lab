"""Investigation 4: Monte Carlo decision instability of the real agent.

Recorded tournaments are replayed exactly (same seeds, so the same history). At sampled decisions of the agent
under study that face a bet, the agent is deep-copied (its opponent model, memory and random state included)
and the copy decides the IDENTICAL information state `repeats` times, each time with a different random seed.
A second copy decides once with `precise_samples` equity draws (the near-deterministic answer of the same
policy). The original agent then decides as it did in the record, so the replay stays identical (checked by
history digest).

Per decision:
  modal share      share of repeats taking the most common action (1.0 = stable)
  flip rate        1 - modal share
  disagreement     share of repeats whose action differs from the precise copy's action
  noise cost       call/fold spots only, chip terms on the precise equity of the agent's OWN model (not truth):
                   regret(action) = best of {call, fold} minus the action's value; noise cost = mean regret of the
                   noisy repeats minus regret of the precise copy's action (can be negative: noise can help a
                   policy whose margins sit away from the chip price). Chips, not ICM.

Reported by street, price bucket, distance of the precise equity from the price, and decision mode.
"""
from __future__ import annotations

import copy
import gzip
import json
import multiprocessing as mp
import os
import random
from collections import Counter, defaultdict

from sng.config import SNGConfig
from sng.engine import derive, digest, play_tournament
from sng.runner import seating_for

from ..personas import make
from .common import boot_ci, mean, price_bucket, r4


class Probe:
    """Wraps one agent; probes some decisions on deep copies, then lets the original act unchanged."""

    def __init__(self, inner, key, rate, repeats, precise):
        self.__dict__.update(inner=inner, key=key, rate=rate, repeats=repeats, precise=precise, rows=[], n=0)

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def __setattr__(self, k, v):
        setattr(self.inner, k, v)

    def new_hand(self, seat, n):
        self.inner.new_hand(seat, n)

    def end_hand(self, res):
        self.inner.end_hand(res)

    def explain(self):
        return self.inner.explain()

    def act(self, obs):
        n = self.__dict__["n"]
        self.__dict__["n"] = n + 1
        if obs.to_call > 0 and random.Random(derive("p7-probe/1", *self.key, n)).random() < self.rate:
            acts = []
            eqs = []
            for j in range(self.repeats):
                c = copy.deepcopy(self.inner)
                c.rng.seed(derive("p7-probe-rep/1", *self.key, n, j))
                a = c.act(obs)
                acts.append(a.kind)
                eqs.append((c.explain() or {}).get("eq"))
            p = copy.deepcopy(self.inner)
            p.rng.seed(derive("p7-probe-precise/1", *self.key, n))
            if hasattr(p, "samples"):
                p.samples = self.precise
            if hasattr(p, "eq_samples"):
                p.eq_samples = max(self.precise, getattr(p, "eq_samples", 0))
            pa = p.act(obs)
            pw = p.explain() or {}
            self.rows.append({"street": obs.street, "price": obs.to_call / (obs.pot + obs.to_call), "pot": obs.pot,
                              "to_call": obs.to_call, "bb": obs.bb, "acts": acts, "eqs": eqs, "precise": pa.kind,
                              "precise_eq": pw.get("eq"), "precise_req": pw.get("eq_needed_icm", pw.get("req")),
                              "mode": pw.get("mode", "e1"), "why": pw.get("why")})
        return self.inner.act(obs)


def _job(args):
    line, spec, rate, repeats, precise = args
    rec = json.loads(line)
    hist = rec["history"]
    cfg = SNGConfig.from_dict(hist["config"])
    seed, t, r = rec["seed"], rec["t"], rec["rotation"]
    agents = []
    for e, s in enumerate(rec["lineup"]):
        a = make(s, derive("sng-agent/1", seed, t, r, e) % (2**31))
        if s == spec:
            a = Probe(a, (seed, t, r, e), rate, repeats, precise)
        agents.append(a)
    h = play_tournament(agents, seating_for(r, cfg.entrants), cfg, seed, t, r)
    same = digest(h) == hist["digest"]
    rows = [dict(x, cluster=(t, r)) for a in agents if isinstance(a, Probe) for x in a.rows]
    return rows, same


def collect(run_dir: str, spec: str, rate: float = 0.05, repeats: int = 30, precise: int = 5000,
            max_tournaments: int = 120, workers: int = 4) -> tuple[list, int, int]:
    with gzip.open(os.path.join(run_dir, "records.jsonl.gz"), "rt") as f:
        lines = f.readlines()[:max_tournaments]
    with mp.get_context("fork").Pool(workers) as pool:
        res = pool.map(_job, [(ln, spec, rate, repeats, precise) for ln in lines], chunksize=2)
    rows = [x for rs, _ in res for x in rs]
    return rows, len(lines), sum(ok for _, ok in res)


def analyse(rows: list, n_tournaments: int, identical: int, rate: float = 0.05, agents_per_table: int = 1) -> dict:
    for r in rows:
        c = Counter(r["acts"])
        r["modal"] = c.most_common(1)[0][1] / len(r["acts"])
        r["disagree"] = sum(a != r["precise"] for a in r["acts"]) / len(r["acts"])
        eqs = [e for e in r["eqs"] if e is not None]
        r["eq_sd"] = (sum((e - sum(eqs) / len(eqs)) ** 2 for e in eqs) / len(eqs)) ** 0.5 if len(eqs) > 1 else None
        cf = r["precise"] in ("c", "f") and all(a in ("c", "f") for a in r["acts"])
        if cf and r["precise_eq"] is not None:
            # chip value of calling on the precise equity (bb); folding = 0. Regret of an action = best - its value.
            v_call = (r["precise_eq"] * (r["pot"] + r["to_call"]) - r["to_call"]) / r["bb"]
            best = max(v_call, 0.0)
            reg = {"c": best - v_call, "f": best}
            r["regret_precise"] = reg[r["precise"]]
            r["regret_noisy"] = sum(reg[a] for a in r["acts"]) / len(r["acts"])
            r["regret_bb"] = r["regret_noisy"] - r["regret_precise"]  # chips lost (or gained) to noise
            r["gap"] = abs(r["precise_eq"] - r["to_call"] / (r["pot"] + r["to_call"]))
        else:
            r["regret_bb"] = r["regret_precise"] = r["regret_noisy"] = None
            r["gap"] = None

    def stats(rs):
        cl = defaultdict(list)
        for r in rs:
            cl[r["cluster"]].append(r)
        reg = [r for r in rs if r["regret_bb"] is not None]
        return {"n": len(rs), "unstable_share": r4(mean(r["modal"] < 0.9 for r in rs)),
                "unstable_ci": boot_ci(cl, lambda x: mean(r["modal"] < 0.9 for r in x)),
                "mean_flip_rate": r4(mean(1 - r["modal"] for r in rs)),
                "mean_disagree_with_precise": r4(mean(r["disagree"] for r in rs)),
                "eq_sd": r4(mean(r["eq_sd"] for r in rs if r["eq_sd"] is not None)),
                "callfold_n": len(reg), "mean_regret_bb": r4(mean(r["regret_bb"] for r in reg)),
                "chip_regret_noisy_bb": r4(mean(r["regret_noisy"] for r in reg)),
                "chip_regret_precise_bb": r4(mean(r["regret_precise"] for r in reg)),
                "regret_ci": boot_ci(cl, lambda x: mean(r["regret_bb"] for r in x if r["regret_bb"] is not None))}
    out = {"tournaments": n_tournaments, "replays_identical": identical, "probed_decisions": len(rows),
           "all": stats(rows), "by_street": {}, "by_price": {}, "by_gap": {}, "by_mode": {}}
    for nm, st in (("pre-flop", 0), ("flop", 1), ("turn", 2), ("river", 3)):
        rs = [r for r in rows if r["street"] == st]
        if rs:
            out["by_street"][nm] = stats(rs)
    for b in ("<0.20", "0.20-0.30", "0.30-0.40", ">=0.40"):
        rs = [r for r in rows if price_bucket(r["price"]) == b]
        if rs:
            out["by_price"][b] = stats(rs)
    for lo, hi, nm in ((0, 0.02, "<0.02"), (0.02, 0.05, "0.02-0.05"), (0.05, 0.1, "0.05-0.10"), (0.1, 2, ">=0.10")):
        rs = [r for r in rows if r["gap"] is not None and lo <= r["gap"] < hi]
        if rs:
            out["by_gap"][nm] = stats(rs)
    for m in sorted({str(r["mode"]) for r in rows}):
        out["by_mode"][m] = stats([r for r in rows if str(r["mode"]) == m])
    tot = sum(r["regret_bb"] for r in rows if r["regret_bb"] is not None)
    out["total_regret_bb_in_probed"] = r4(tot)
    out["est_regret_per_agent_per_tournament_bb"] = r4(tot / rate / max(1, n_tournaments) / max(1, agents_per_table))
    out["note"] = ("noise cost is against the agent's own model at high precision, chip terms, call/fold spots only; "
                   "per-tournament figure scales the sampled spots by the sampling rate")
    return out
