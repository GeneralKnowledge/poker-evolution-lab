"""Candidate O1 (read-only): L1.1's opponent ranges vs the fixed-mixture range observer, against actual holdings.

Nothing here changes a decision. The observer (`poker.reads.selfcheck.SelfCheck` on the frozen v2 tables, accepted
22 Dec as the fixed-mixture range observer) runs LIVE beside the study agent, fed exactly the public observations
the agent receives, and its ranges are recorded at each of the agent's decisions. The tournament itself is the
ordinary recorded self-play tournament (the observer wrapper forwards every call unchanged; the history digest is
checked against a plain run).

At every decision of the study agent (slot 0) that faces a bet and records modelled ranges (sampled as in the
equity investigation: every facing-all-in decision, `pre_cap` / `post_cap` of the others), for the live opponents:

  holding prediction   -log p(actual holding) under each model, nats (EPS floor 0.01 for all three models), and
                       whether the holding is inside the model's 80% set (mass strictly above it < 0.8)
                         L    L1.1's own range: uniform over the top `width` share of starting combos, narrowed to
                              the top `keep` share of hands on this board where L1.1 narrows (its own sampler's rule)
                         F    fixed-mixture observer (tempers 1 / .5 / .25 / 0 at the prior weights .4/.3/.2/.1)
                         A    the same observer with its per-player trust weights (v3 as run; unproven component)
  equity               bL / bF / bA: pot share against those ranges (bL = L1.1's own sampler, `precise` draws;
                       bF, bA = weighted sampling from the mixture, same number of draws); c = against the actual
                       holdings (exact when <= 2 board cards are missing, else 4,000 runouts). Never the hand result.

Strata: street, price, number of opponents, aggressor type (and whether that type was in the observer's training
population), facing all-in, hands the observer has seen of the aggressor. Intervals: 95% bootstrap over tournaments.
"""
from __future__ import annotations

import gzip
import json
import math
import multiprocessing as mp
import os
import random
import time
from collections import defaultdict

from poker.reads import ranges as R
from poker.reads.player import PlayerModel
from poker.reads.ranges_v2 import Tables
from poker.reads.selfcheck import PRIOR, SelfCheck
from poker.reference import CURRENT, provenance
from poker.strategy.cards import DECK
from poker.strategy.equity import preflop_percentile_table
from poker.strategy.fasteval import ID, ev
from poker.strategy.ranges import combos_by_strength, equity_vs_ranges
from sng.config import SNGConfig, PRESETS
from sng.engine import derive
from sng.runner import check_seed

from ..detect import walk
from ..populations import resolve
from ..record import play_recorded, plain_digest
from .common import BOARD_N, boot_ci, mean, opp_bucket, price_bucket, r4, true_equity

TABLES_PATH = "results/range_v2_tables.json"
FORGET = 0.995          # as accepted (range v3 pre-registration)
SHARP = PRIOR  # (0.4, 0.3, 0.2, 0.1), the accepted prior
EPS = R.EPS
_TABLES = None


def _tables():
    global _TABLES
    if _TABLES is None:
        _TABLES = Tables.load(TABLES_PATH)
    return _TABLES


def observer_training_types() -> set:
    from research.range_v2_fit import TRAIN_FIELDS
    return {x for f in TRAIN_FIELDS.values() for x in f}


class ObserveWrap:
    """Forwards every call to the wrapped (receipt) agent unchanged; feeds the observer the same observations and
    records its ranges after each decision (one entry per act, aligned with the receipts)."""

    def __init__(self, inner):
        self.__dict__.update(inner=inner, model=PlayerModel(), hand_no=0, snaps=[],
                             sc=SelfCheck(_tables(), prior=SHARP, forget=FORGET))

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def __setattr__(self, k, v):
        if k in ("model", "hand_no", "snaps", "sc"):
            self.__dict__[k] = v
        else:
            setattr(self.inner, k, v)

    def new_hand(self, seat, n):
        self.__dict__["hand_no"] += 1
        self.inner.new_hand(seat, n)

    def end_hand(self, res):
        self.model.update(res)
        self.inner.end_hand(res)

    def explain(self):
        return self.inner.explain()

    def act(self, obs):
        stats = {s: R.player_stats(self.model, obs.players[s]) for s in range(obs.n_players) if s != obs.seat}
        seen = {s: self.model.hands(obs.players[s]) for s in stats}
        self.sc.observe(obs, lambda s: (stats[s]["vpip"], seen[s]), self.hand_no)
        a = self.inner.act(obs)
        snap = None
        if obs.to_call > 0:
            snap = {"F": mixture(self.sc, obs, fixed=True), "A": mixture(self.sc, obs, fixed=False),
                    "seen": seen, "hole": list(obs.hole)}
        self.snaps.append(snap)
        return a


def mixture(sc: SelfCheck, obs, fixed: bool) -> dict:
    """seat -> {combo index: probability}: SelfCheck.ranges with either the prior weights or the per-player ones."""
    dead = set(obs.hole) | set(obs.board)
    out = {}
    for s, per in sc.lw.items():
        if not obs.active[s]:
            continue
        w = list(PRIOR) if fixed else sc.weights(obs.players[s])
        live = [i for i in per[0] if not (set(R.combos()[i][0]) & dead)]
        mix = dict.fromkeys(live, 0.0)
        for k, lw in enumerate(per):
            m = max(lw[i] for i in live)
            e = {i: math.exp(lw[i] - m) for i in live}
            z = sum(e.values())
            for i in live:
                mix[i] += w[k] * e[i] / z
        n = len(live)
        out[s] = {i: (1 - EPS) * v + EPS / n for i, v in mix.items()}
    return out


_INDEX = None


def _index():
    global _INDEX
    if _INDEX is None:
        _INDEX = {frozenset(h): i for i, (h, _) in enumerate(R.combos())}
    return _INDEX


def l1_range(width: float, keep: float | None, board: list, dead: set) -> dict:
    """L1.1's range as a distribution (its sampler's rule made explicit): uniform over the live combos among the
    top `width` share by starting strength; post-flop, kept to those inside the top `keep` share of all live hands
    on this board (the exact quantile its sampler estimates from 120 random hands); EPS floor over all live combos."""
    order = combos_by_strength()
    k = max(10, min(len(order), int(width * len(order))))
    idx = _index()
    top = [idx[frozenset(h)] for h in order[:k] if h[0] not in dead and h[1] not in dead]
    live_all = [i for i, (h, _) in enumerate(R.combos()) if not (set(h) & dead)]
    if keep is not None and keep < 0.999 and len(board) >= 3:
        b = [ID[c] for c in board]
        score = {i: ev(b + [ID[c] for c in R.combos()[i][0]]) for i in live_all}
        srt = sorted(score.values())
        th = srt[min(len(srt) - 1, max(0, int(keep * len(srt)) - 1))]
        kept = [i for i in top if score[i] <= th]
        top = kept or top
    if not top:
        top = live_all
    n, m = len(live_all), len(top)
    p = dict.fromkeys(live_all, EPS / n)
    for i in top:
        p[i] += (1 - EPS) / m
    return p


def mixture_equity(hole, board, dists: list, samples: int, rng: random.Random) -> float:
    """Pot share against opponents drawn from explicit combo distributions (rejection on card clashes)."""
    prepared = []
    for d in dists:
        keys = list(d)
        cum, acc = [], 0.0
        for i in keys:
            acc += d[i]
            cum.append(acc)
        prepared.append((keys, cum))
    base_dead = set(hole) | set(board)
    need = 5 - len(board)
    board_i, hole_i = [ID[c] for c in board], [ID[c] for c in hole]
    total = 0.0
    for _ in range(samples):
        dead = set(base_dead)
        opp = []
        for keys, cum in prepared:
            for _try in range(50):
                h = R.combos()[rng.choices(keys, cum_weights=cum)[0]][0]
                if h[0] not in dead and h[1] not in dead:
                    break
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
    return total / samples


def _score(dist: dict, truth_idx: int) -> tuple[float, bool]:
    pt = dist.get(truth_idx, 1e-12)
    above = sum(x for x in dist.values() if x > pt)
    return -math.log(pt), above < 0.8


def rows_of(rec: dict, snaps: list, train_types: set, pre_cap: float, post_cap: float, precise: int) -> list:
    hands = {hd["h"]: hd for hd in rec["history"]["hands"]}
    rng = random.Random(derive("p7-o1-rangecal/1", rec["seed"], rec["t"], rec["rotation"]))
    lineup = rec["lineup"]
    flows = {h: list(walk(hd)) for h, hd in hands.items()}
    idx = _index()
    rows, j = [], 0
    for d in rec["decisions"]:
        if d["e"] != 0:
            continue
        snap = snaps[j]
        j += 1
        w = d.get("why") or {}
        if snap is None or d["to_call"] <= 0 or not isinstance(w, dict) or "widths" not in w:
            continue
        hd = hands[d["h"]]
        if list(hd["hole"][d["seat"]]) != snap["hole"] and set(hd["hole"][d["seat"]]) != set(snap["hole"]):
            raise RuntimeError("observer snapshot out of step with the history")
        m = len(hd["seats"])
        folded = {a[1] for a in hd["actions"][:d["k"]] if a[2] == "f"}
        opps = [i for i in range(m) if i != d["seat"] and i not in folded]
        widths, keeps = list(w["widths"]), (list(w["keeps"]) if "keeps" in w else None)
        if not opps or len(widths) != len(opps) or any(s not in snap["F"] for s in opps):
            continue
        if not d["facing_allin"] and rng.random() > (post_cap if d["street"] > 0 else pre_cap):
            continue
        board = hd["board"][:BOARD_N[d["street"]]]
        hole = hd["hole"][d["seat"]]
        dead = set(hole) | set(board)
        L = [l1_range(wd, (keeps[n] if keeps else None), board, dead) for n, wd in enumerate(widths)]
        F = [snap["F"][s] for s in opps]
        A = [snap["A"][s] for s in opps]
        nll = {"L": 0.0, "F": 0.0, "A": 0.0}
        cov = {"L": 0, "F": 0, "A": 0}
        for n, s in enumerate(opps):
            ti = idx[frozenset(hd["hole"][s])]
            for name, dist in (("L", L[n]), ("F", F[n]), ("A", A[n])):
                x, inside = _score(dist, ti)
                nll[name] += x
                cov[name] += inside
        bL = equity_vs_ranges(hole, board, widths, precise, rng, keeps)
        bF = mixture_equity(hole, board, F, precise, rng)
        bA = mixture_equity(hole, board, A, precise, rng)
        c = true_equity([hole] + [hd["hole"][i] for i in opps], board, 0, 4000, rng)
        _k, (_inv, sbets, _beh), _after = flows[d["h"]][d["k"]]
        excess = max(0, max(sbets) - (sbets[d["seat"]] + d["to_call"]))
        agg = d["last_aggressor"]
        agg_type = lineup[hd["entrants"][agg]] if agg is not None and agg != d["seat"] else "none"
        rows.append({
            "cluster": [rec["t"], rec["rotation"]], "street": d["street"], "n_opp": len(opps), "agg_type": agg_type,
            "agg_in_training": agg_type in train_types, "agg_seen": snap["seen"].get(agg, 0) if agg is not None else 0,
            "price": d["pot_odds"], "facing_allin": d["facing_allin"], "action": d["action"][0],
            "a": w["eq"], "bL": bL, "bF": bF, "bA": bA, "c": c,
            "nllL": nll["L"] / len(opps), "nllF": nll["F"] / len(opps), "nllA": nll["A"] / len(opps),
            "covL": cov["L"] / len(opps), "covF": cov["F"] / len(opps), "covA": cov["A"] / len(opps),
            "req": w.get("eq_needed_icm", w.get("req")), "pot": d["pot"] - excess, "to_call": d["to_call"],
            "bb": hd["bb"]})
    if j != len(snaps):
        raise RuntimeError("observer snapshots and slot-0 decisions do not line up")
    return rows


def _job(args):
    lineup, seed, t, cfg_d, pre_cap, post_cap, precise, verify, allow_confirm = args
    preflop_percentile_table()
    cfg = SNGConfig.from_dict(cfg_d)
    train = observer_training_types()
    rows, checked, mism = [], 0, 0
    for r in range(cfg.entrants):
        holder = {}

        def wrap(e, a, holder=holder):
            if e == 0:
                holder["w"] = ObserveWrap(a)
                return holder["w"]
            return a
        rec = play_recorded(lineup, seed, t, r, cfg, wrap=wrap)
        if r < verify:
            checked += 1
            mism += plain_digest(lineup, seed, t, r, cfg) != rec["history"]["digest"]
        rows += rows_of(rec, holder["w"].snaps, train, pre_cap, post_cap, precise)
    return rows, checked, mism


def run(population: str, seed: int, blocks: int, out: str, pre_cap: float = 0.4, post_cap: float = 0.15,
        precise: int = 1000, workers: int = 4, verify: int = 1, allow_confirm: bool = False,
        cfg: str = "standard") -> dict:
    purpose = check_seed(seed, allow_confirm=allow_confirm)
    pop = resolve(population, None)
    if pop["purpose"] == "adversarial":
        raise SystemExit("O1 measures calibration on evaluation/diagnostic populations; adversarial runs are separate")
    lineup = pop["lineup"]
    c = PRESETS[cfg]
    t0 = time.time()
    jobs = [(lineup, seed, t, c.to_dict(), pre_cap, post_cap, precise, verify, allow_confirm) for t in range(blocks)]
    rows, checked, mism = [], 0, 0
    with mp.get_context("fork").Pool(workers) as pool:
        for rs, ch, mm in pool.imap_unordered(_job, jobs):
            rows += rs
            checked += ch
            mism += mm
    res = {"population": population, "seed": seed, "seed_purpose": purpose, "blocks": blocks, "lineup": lineup,
           "study_agent": lineup[0], "observer": {"tables": TABLES_PATH, "forget": FORGET, "prior": SHARP},
           "provenance": provenance(CURRENT), "logging_only_check": {"checked": checked, "mismatches": mism},
           "seconds": round(time.time() - t0, 1), **analyse(rows)}
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    with gzip.open(out.replace(".json", "_rows.jsonl.gz"), "wt") as f:
        for x in rows:
            f.write(json.dumps(x) + "\n")
    json.dump(res, open(out, "w"), indent=1, default=str)
    return res


# ----------------------------------------------------------------------------------------------------- analysis

MODELS = ("L", "F", "A")


def _clusters(rows):
    cl = defaultdict(list)
    for x in rows:
        cl[tuple(x["cluster"])].append(x)
    return cl


def _ece(rows, b):
    """Calibration error of equity b against c: |mean b - mean c| per 0.1 bin of b, weighted by bin size."""
    if not rows:
        return None
    bins = defaultdict(list)
    for x in rows:
        bins[min(9, int(x[b] * 10))].append(x)
    return sum(len(v) * abs(mean(y[b] for y in v) - mean(y["c"] for y in v)) for v in bins.values()) / len(rows)


def group(rows) -> dict:
    if not rows:
        return {"n": 0}
    cl = _clusters(rows)
    g = {"n": len(rows), "c": r4(mean(x["c"] for x in rows))}
    for m in MODELS:
        g["b" + m] = r4(mean(x["b" + m] for x in rows))
        g["bias" + m] = r4(mean(x["b" + m] - x["c"] for x in rows))
        g["mae" + m] = r4(mean(abs(x["b" + m] - x["c"]) for x in rows))
        g["nll" + m] = r4(mean(x["nll" + m] for x in rows))
        g["cov80" + m] = r4(mean(x["cov" + m] for x in rows))
    g["mae_F_minus_L"] = g["maeF"] - g["maeL"] if g["maeF"] is not None else None
    g["mae_F_minus_L"] = r4(g["mae_F_minus_L"])
    g["mae_F_minus_L_ci"] = boot_ci(cl, lambda xs: mean(abs(x["bF"] - x["c"]) - abs(x["bL"] - x["c"]) for x in xs))
    g["nll_F_minus_L"] = r4(g["nllF"] - g["nllL"])
    g["nll_F_minus_L_ci"] = boot_ci(cl, lambda xs: mean(x["nllF"] - x["nllL"] for x in xs))
    g["biasL_ci"] = boot_ci(cl, lambda xs: mean(x["bL"] - x["c"] for x in xs))
    g["biasF_ci"] = boot_ci(cl, lambda xs: mean(x["bF"] - x["c"] for x in xs))
    return g


def _by(rows, key) -> dict:
    out = defaultdict(list)
    for x in rows:
        out[key(x)].append(x)
    return {k: group(v) for k, v in sorted(out.items(), key=lambda kv: str(kv[0]))}


def _calib(rows) -> dict:
    out = {}
    for m in MODELS:
        bins = defaultdict(list)
        for x in rows:
            bins[min(9, int(x["b" + m] * 10))].append(x)
        out[m] = {f"{k / 10:.1f}": {"n": len(v), "b": r4(mean(y["b" + m] for y in v)), "c": r4(mean(y["c"] for y in v))}
                  for k, v in sorted(bins.items())}
    return out


def analyse(rows: list) -> dict:
    allin = [x for x in rows if x["facing_allin"]]
    street = {0: "pre-flop", 1: "flop", 2: "turn", 3: "river"}
    seen = lambda x: next(f"{lo}-{hi}" for lo, hi in ((0, 10), (10, 30), (30, 60), (60, 10**9))  # noqa: E731
                          if lo <= x["agg_seen"] < hi)
    return {
        "all": group(rows), "facing_allin": group(allin),
        "ece_allin": {m: r4(_ece(allin, "b" + m)) for m in MODELS},
        "ece_allin_F_minus_L_ci": boot_ci(_clusters(allin), lambda xs: (_ece(xs, "bF") - _ece(xs, "bL")) if xs else None),
        "by": {
            "street": _by(rows, lambda x: street[x["street"]]),
            "street_x_allin": _by(rows, lambda x: f"{street[x['street']]} | {'all-in' if x['facing_allin'] else 'bet'}"),
            "price": _by(rows, lambda x: price_bucket(x["price"])),
            "opponents": _by(rows, lambda x: opp_bucket(x["n_opp"])),
            "aggressor_type": _by(rows, lambda x: x["agg_type"]),
            "aggressor_in_observer_training": _by(rows, lambda x: "in training" if x["agg_in_training"] else "not in training"),
            "hands_seen_of_aggressor": _by(rows, seen),
        },
        "calibration_allin": _calib(allin),
        "note": ("read-only: no decision uses the observer. L = L1.1's own range, F = fixed-mixture observer, "
                 "A = observer with per-player trust (unproven). bias = mean(b - c); mae = mean |b - c|; nll in "
                 "nats per live opponent; chips not involved."),
    }


# ------------------------------------------------------------------------------------- O1 gates (pre-registered)

def _load_rows(path: str, tag: str) -> list:
    with gzip.open(path.replace(".json", "_rows.jsonl.gz"), "rt") as f:
        rows = [json.loads(ln) for ln in f]
    for x in rows:
        x["cluster"] = [tag] + list(x["cluster"])
    return rows


def decide(gated: dict) -> dict:
    """gated: population -> result JSON path. Applies G1-G4 of experiments/o1_observer_calibration_prereg.md."""
    per = {p: _load_rows(path, p) for p, path in gated.items()}
    for p, path in gated.items():
        chk = json.load(open(path))["logging_only_check"]
        if chk["mismatches"] or not chk["checked"]:
            raise SystemExit(f"{p}: logging-only check failed {chk}")
    rows = [x for v in per.values() for x in v]
    nll = lambda xs: mean(x["nllF"] - x["nllL"] for x in xs)  # noqa: E731
    mae = lambda xs: mean(abs(x["bF"] - x["c"]) - abs(x["bL"] - x["c"]) for x in xs) if xs else None  # noqa: E731
    g1_pool = boot_ci(_clusters(rows), nll)
    g1_each = {p: boot_ci(_clusters(v), nll) for p, v in per.items()}
    g1 = g1_pool[1] < 0 and all(ci[1] < 0 for ci in g1_each.values())
    g2_ci = boot_ci(_clusters(rows), mae)
    allin = [x for x in rows if x["facing_allin"]]
    g3_ci = boot_ci(_clusters(allin), mae)
    street = {0: "pre-flop", 1: "flop", 2: "turn", 3: "river"}
    keys = {"street_x_allin": lambda x: f"{street[x['street']]} | {'all-in' if x['facing_allin'] else 'bet'}",
            "price": lambda x: price_bucket(x["price"]), "opponents": lambda x: opp_bucket(x["n_opp"]),
            "aggressor_type": lambda x: x["agg_type"]}
    harms, strata = [], {}
    for kname, kf in keys.items():
        groups = defaultdict(list)
        for x in rows:
            groups[kf(x)].append(x)
        for k, v in groups.items():
            if len(v) < 100:
                continue
            m, ci = mae(v), boot_ci(_clusters(v), mae)
            strata[f"{kname}: {k}"] = {"n": len(v), "mae_F_minus_L": r4(m), "ci": ci}
            if m > 0.01 and ci[0] is not None and ci[0] > 0:
                harms.append(f"{kname}: {k}")
    gates = {"G1": g1, "G2": g2_ci[1] < 0, "G3": g3_ci[1] < 0, "G4": not harms}
    if all(gates.values()):
        verdict = "credible input for a separate decision candidate (O2)"
    elif gates["G1"] and not gates["G3"]:
        verdict = "reads holdings better but does not fix the all-in gap"
    elif not gates["G1"]:
        verdict = "no evidence the observer is a better opponent model at L1.1's decision points"
    else:
        verdict = "mixed: see gates"
    return {"gates": gates, "verdict": verdict, "n": len(rows), "n_allin": len(allin),
            "G1": {"pooled_mean": r4(nll(rows)), "pooled_ci": g1_pool,
                   "each": {p: {"mean": r4(nll(v)), "ci": g1_each[p]} for p, v in per.items()}},
            "G2": {"mean": r4(mae(rows)), "ci": g2_ci}, "G3": {"mean": r4(mae(allin)), "ci": g3_ci},
            "G4": {"harmed_strata": harms, "strata": strata}, "pooled": analyse(rows)}
