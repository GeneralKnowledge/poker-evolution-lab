"""Hidden Information Intelligence Test (HIIT): does frozen L1.1 extract decision value from opponents' behaviour?

User proposal 22 Dec 19:22 (measurement milestone, not a strategy candidate). Recorded tournaments are replayed
exactly; at sampled decisions of the agent under study (slot 0) the agent is deep-copied and the copy decides the
IDENTICAL state under several information conditions. The original then acts as recorded (history digest checked).
Every condition runs the SAME decision code; only the information reaching it changes.

Where L1.1 uses opponent behaviour (from reading its code):
  ranges      pre-flop width from whether the player raised / re-raised this hand and its VPIP / PFR history;
              post-flop narrowing from this hand's post-flop raises and calls and its aggression history
  statistics  fold-to-bet and fold-to-3-bet history (bluff and 3-bet decisions); went-to-showdown history (E1-B's
              confidence weight on calls)
  not used    bet sizes (only raise vs call), cards shown at showdown, recency of behaviour

Conditions (a 2 x 2 of cards x behaviour, plus a split of behaviour into this hand vs history):
  A      normal: what L1.1 really sees
  B      oracle: opponents' actual hole cards replace the modelled ranges in every equity computation; statistics
         unchanged (the user's B and D are the same cell for L1.1: its behaviour reading is the range model)
  B0     cards only: as B, statistics reset to the population priors
  C_hand behaviour of THIS hand blinded: each live opponent's range is "a hand this player plays" (its VPIP-based
         width, no narrowing), statistics unchanged
  C_all  all behaviour blinded: any live hand for every opponent, statistics at the population priors
Oracle equity uses the same number of Monte Carlo runouts as the agent's own equity, so precision is not a
difference between conditions. Each condition is decided `repeats` times with the same per-repeat random seeds
across conditions (paired), giving action frequencies.

Per decision: action frequencies and modal action per condition, mean equity per condition, the true equity against
the actual holdings (exact when <= 2 board cards are missing, else 4,000 runouts), and, where the choice is between
calling and folding, the chip value of each condition's action against the actual holdings and its regret.
Range calibration for A vs C ranges (log loss of the actual holding, 80% set coverage, equity error).

Controlled behavioural counterfactuals (post-flop decisions facing a bet; this hand's cards and all else fixed):
  size        the facing bet recorded as half vs double its size (only the history entry changes)
  line        the aggressor's earlier post-flop call recorded as a raise (check-call vs check-raise)
  history     the aggressor's statistics replaced by an aggressive vs a passive history of 60 hands
  For each: the agent's equity under both versions with identical random seeds, and its action.
  Bluffing-vs-value history and recent behaviour change have no input channel in L1.1 (shown cards are not read;
  statistics are cumulative counts), reported as structural findings.
"""
from __future__ import annotations

import copy
import gzip
import itertools
import json
import math
import multiprocessing as mp
import os
import random
from collections import Counter, defaultdict
from dataclasses import replace

from poker.agents import e1b_hu as _m_e1b_hu
from poker.agents import l1_shovecall as _m_sc
from poker.agents import mathematical as _m_math
from poker.agents.opponent_model import OpponentModel
from poker.strategy import ranges as _m_ranges
from poker.strategy.cards import DECK
from poker.strategy.fasteval import ID, ev
from sng.config import SNGConfig
from sng.engine import derive, digest, play_tournament
from sng.runner import seating_for

from ..personas import make
from .common import BOARD_N, boot_ci, mean, opp_bucket, price_bucket, r4, true_equity
from .rangecal import _index, _score, l1_range

CONDITIONS = ("A", "B", "B0", "C_hand", "C_all")
_ORIGINAL = _m_ranges.equity_vs_ranges
_CTX: list = []  # (condition, agent, obs, opponent holes by seat, counters)
READER = None    # optional extra read-only arm: callable(obs, seat, agent_view) -> dict (see score_reader)
STATS = ("vpip", "pfr", "agg", "fold_to_bet", "fold_to_3bet", "wtsd")


def load_reader(spec: str | None):
    """'module:function' -> callable, or None."""
    global READER
    if spec:
        import importlib
        mod, _, fn = spec.partition(":")
        READER = getattr(importlib.import_module(mod), fn)
    return READER


def _dispatch(hole, board, widths, samples, rng, keeps=None):
    if not _CTX or _CTX[-1][0] == "A":
        return _ORIGINAL(hole, board, widths, samples, rng, keeps)
    cond, agent, obs, holes, stats = _CTX[-1]
    seats = _seats_for(obs, len(widths))
    if seats is None:
        stats["unmapped"] += 1
        return _ORIGINAL(hole, board, widths, samples, rng, keeps)
    if cond in ("B", "B0"):
        return oracle_equity(hole, board, [holes[s] for s in seats], samples, rng)
    if cond == "C_hand":
        w = [max(0.02, agent.model.preflop_width(obs.players[s], False, False)) for s in seats]
        return _ORIGINAL(hole, board, w, samples, rng, None)
    return _ORIGINAL(hole, board, [1.0] * len(seats), samples, rng, None)  # C_all


def install():
    for mod in (_m_math, _m_e1b_hu, _m_sc):
        if getattr(mod, "equity_vs_ranges", None) is not _dispatch:
            mod.equity_vs_ranges = _dispatch


def _seats_for(obs, n):
    live = [s for s in range(obs.n_players) if s != obs.seat and obs.active[s]]
    if n == len(live):
        return live
    if n == 1:  # shove response: the lone shover (last pre-flop raiser)
        r = [e.seat for e in obs.history if e.street == 0 and e.kind == "r" and e.seat != obs.seat]
        return r[-1:] or None
    return None


def oracle_equity(hole, board, opp_holes, samples, rng) -> float:
    """Pot share against the actual opponent holdings with `samples` random runouts (same precision as the agent)."""
    dead = set(hole) | set(board) | {c for h in opp_holes for c in h}
    rest = [ID[c] for c in DECK if c not in dead]
    b, mine = [ID[c] for c in board], [ID[c] for c in hole]
    hs = [[ID[c] for c in h] for h in opp_holes]
    need = 5 - len(board)
    tot = 0.0
    for _ in range(samples):
        full = b + (rng.sample(rest, need) if need else [])
        m = ev(full + mine)
        sc = [ev(full + h) for h in hs]
        best = min(sc + [m])
        if m == best:
            tot += 1.0 / (1 + sc.count(best))
    return tot / samples


def _decide(agent, obs, cond, holes, seed, stats):
    c = copy.deepcopy(agent)
    c.rng.seed(seed)
    if cond in ("B0", "C_all"):
        c.model = OpponentModel()
    _CTX.append((cond, c, obs, holes, stats))
    try:
        a = c.act(obs)
    finally:
        _CTX.pop()
    w = c.explain() or {}
    return a.kind, w.get("eq")


class HIITProbe:
    def __init__(self, inner, key, rate, repeats, hands):
        self.__dict__.update(inner=inner, key=key, rate=rate, repeats=repeats, hands=hands, rows=[], cf=[], n=0,
                             hand_no=0, stats=Counter())

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def __setattr__(self, k, v):
        setattr(self.inner, k, v)

    def new_hand(self, seat, n):
        self.__dict__["hand_no"] += 1
        self.inner.new_hand(seat, n)

    def end_hand(self, res):
        self.inner.end_hand(res)

    def explain(self):
        return self.inner.explain()

    def act(self, obs):
        n = self.__dict__["n"]
        self.__dict__["n"] = n + 1
        if random.Random(derive("hiit-sample/1", *self.key, n)).random() < self.rate:
            hd = self.hands[self.hand_no - 1]
            if set(hd["hole"][obs.seat]) != set(obs.hole):
                raise RuntimeError("probe out of step with the recorded history")
            self._probe(obs, hd, n)
        return self.inner.act(obs)

    def _probe(self, obs, hd, n):
        holes = {s: tuple(hd["hole"][s]) for s in range(obs.n_players) if s != obs.seat}
        res = {}
        for cond in CONDITIONS:
            acts, eqs = [], []
            for j in range(self.repeats):
                k, e = _decide(self.inner, obs, cond, holes, derive("hiit-rep/1", *self.key, n, j), self.stats)
                acts.append(k)
                eqs.append(e)
            res[cond] = {"acts": acts, "eq": mean(x for x in eqs if x is not None) if any(x is not None for x in eqs) else None}
        live = [s for s in range(obs.n_players) if s != obs.seat and obs.active[s]]
        rng = random.Random(derive("hiit-truth/1", *self.key, n))
        c = true_equity([tuple(obs.hole)] + [holes[s] for s in live], list(obs.board), 0, 4000, rng) if live else None
        excess = max(0, max(obs.bets) - (obs.my_bet + obs.to_call)) if obs.bets else 0
        row = {"cluster": list(self.key[1:3]), "street": obs.street, "to_call": obs.to_call, "pot": obs.pot - excess,
               "bb": obs.bb, "n_opp": len(live), "res": res, "c": c, "stack_bb": obs.my_stack / obs.bb,
               "facing_allin": obs.to_call > 0 and (obs.to_call >= obs.my_stack or any(
                   obs.stacks[s] == 0 for s in live)),
               "agg_seat": _last_aggressor(obs), "calibration": self._calibration(obs, hd, live)}
        row["agg_name"] = obs.players[row["agg_seat"]] if row["agg_seat"] is not None else None
        if READER is not None:
            row["reader"] = self._reader(obs, hd, live)
        self.rows.append(row)
        if obs.street > 0 and obs.to_call > 0 and row["agg_seat"] is not None:
            self._counterfactuals(obs, holes, n, row)

    def _reader(self, obs, hd, live):
        """Run the extra reader arm (it sees public information only) and score it against the recorded truth."""
        idx = _index()
        k = len(obs.history)
        out = []
        for s in live:
            ps = self.inner.model.get(obs.players[s])
            view = {**{x: ps.est(x) for x in STATS}, "hands": ps.hands}
            try:
                b = READER(copy.deepcopy(obs), s, view) or {}
            except Exception as ex:  # noqa: BLE001 - a broken reader is reported, never allowed to stop the replay
                out.append({"error": repr(ex)[:200]})
                continue
            sc = {"seat_rel": (s - obs.seat) % obs.n_players}
            if "range" in b:
                x, inside = _score({int(i): float(v) for i, v in b["range"].items()}, idx[frozenset(hd["hole"][s])])
                sc["range_nll"], sc["range_cov80"] = x, inside
            if "strength" in b:
                pair = true_equity([tuple(obs.hole), tuple(hd["hole"][s])], list(obs.board), 0, 2000,
                                   random.Random(derive("hiit-reader/1", *self.key, k, s)))
                sc["strength"], sc["strength_truth"] = float(b["strength"]), 1.0 - pair
            if "next_action" in b:
                nxt = next((a[2] for a in hd["actions"][k + 1:] if a[1] == s), None)
                if nxt is not None:
                    p = max(1e-6, float(b["next_action"].get(nxt, 0.0)))
                    sc["next_action"], sc["next_action_nll"] = nxt, -math.log(p)
            out.append(sc)
        return out

    def _calibration(self, obs, hd, live):
        """Log loss / 80% coverage of the actual holdings under A's ranges and the two blinded range rules."""
        try:
            widths, keeps = self.inner._ranges(obs)
        except Exception:  # noqa: BLE001 - agents without the E1 range model
            return None
        if len(widths) != len(live):
            return None
        dead = set(obs.hole) | set(obs.board)
        idx = _index()
        out = {"A": [0.0, 0], "C_hand": [0.0, 0], "C_all": [0.0, 0]}
        for i, s in enumerate(live):
            ti = idx[frozenset(hd["hole"][s])]
            wh = max(0.02, self.inner.model.preflop_width(obs.players[s], False, False))
            for name, (w, k) in (("A", (widths[i], keeps[i])), ("C_hand", (wh, None)), ("C_all", (1.0, None))):
                x, inside = _score(l1_range(w, k, list(obs.board), dead), ti)
                out[name][0] += x / len(live)
                out[name][1] += inside / len(live)
        return out

    def _counterfactuals(self, obs, holes, n, row):
        agg = row["agg_seat"]
        hist = list(obs.history)
        variants = {}
        # size: the facing bet (last event of the aggressor on this street) at half vs double size
        k = max((i for i, e in enumerate(hist) if e.seat == agg and e.street == obs.street and e.kind == "r"),
                default=None)
        if k is not None:
            e = hist[k]
            base = max(1, e.amount)
            variants["size"] = (replace(obs, history=hist[:k] + [replace(e, amount=max(1, base // 2))] + hist[k + 1:]),
                                replace(obs, history=hist[:k] + [replace(e, amount=base * 2)] + hist[k + 1:]))
        # line: an earlier post-flop call by the aggressor recorded as a raise
        j = max((i for i, e in enumerate(hist) if e.seat == agg and 0 < e.street < obs.street and e.kind == "c"
                 and e.to_call > 0), default=None)
        if j is not None:
            e = hist[j]
            variants["line"] = (obs, replace(obs, history=hist[:j] + [replace(e, kind="r", amount=e.amount * 2)]
                                             + hist[j + 1:]))
        out = {}
        for name, (o1, o2) in variants.items():
            out[name] = [self._one(o1, holes, n, name, 0), self._one(o2, holes, n, name, 1)]
        name = obs.players[agg]
        out["history"] = [self._one(obs, holes, n, "history", 0, (name, "passive")),
                          self._one(obs, holes, n, "history", 1, (name, "aggressive"))]
        self.cf.append({"cluster": row["cluster"], "street": obs.street, "c": row["c"], "res": out,
                        "agg_name": name})

    def _one(self, obs, holes, n, tag, v, hist_override=None):
        c = copy.deepcopy(self.inner)
        c.rng.seed(derive("hiit-cf/1", *self.key, n, tag))  # same seed for both versions: paired
        if hist_override:
            _set_history(c.model, *hist_override)
        _CTX.append(("A", c, obs, holes, self.stats))
        try:
            a = c.act(obs)
        finally:
            _CTX.pop()
        return {"act": a.kind, "eq": (c.explain() or {}).get("eq")}


def _set_history(model, name, kind):
    """Replace one player's statistics by a fabricated 60-hand history: aggressive or passive."""
    ps = model.get(name)
    ps.hands = 60
    agg = kind == "aggressive"
    for stat, (hits, chances) in {"vpip": (36 if agg else 9, 60), "pfr": (27 if agg else 4, 60),
                                  "agg": (30 if agg else 6, 40), "fold_to_bet": (8 if agg else 20, 30),
                                  "fold_to_3bet": (3 if agg else 8, 10), "wtsd": (12 if agg else 6, 30),
                                  "cbet": (14 if agg else 4, 16)}.items():
        ps.stats[stat].hits, ps.stats[stat].chances = float(hits), float(chances)


def _last_aggressor(obs):
    for e in reversed(obs.history):
        if e.kind == "r" and e.seat != obs.seat:
            return e.seat
        if e.street < obs.street:
            break
    return None


def _job(args):
    line, spec, rate, repeats, reader = args
    install()
    load_reader(reader)
    rec = json.loads(line)
    hist = rec["history"]
    cfg = SNGConfig.from_dict(hist["config"])
    seed, t, r = rec["seed"], rec["t"], rec["rotation"]
    agents = []
    for e, s in enumerate(rec["lineup"]):
        a = make(s, derive("sng-agent/1", seed, t, r, e) % (2**31))
        if e == 0:
            a = HIITProbe(a, (seed, t, r, e), rate, repeats, hist["hands"])
        agents.append(a)
    h = play_tournament(agents, seating_for(r, cfg.entrants), cfg, seed, t, r)
    p = agents[0]
    return p.rows, p.cf, digest(h) == hist["digest"], dict(p.stats), rec["lineup"]


def collect(run_dir: str, spec: str | None = None, rate: float = 0.3, repeats: int = 6, max_tournaments: int = 10**9,
            workers: int = 4, reader: str | None = None):
    with gzip.open(os.path.join(run_dir, "records.jsonl.gz"), "rt") as f:
        lines = f.readlines()[:max_tournaments]
    with mp.get_context("fork").Pool(workers) as pool:
        out = pool.map(_job, [(ln, spec, rate, repeats, reader) for ln in lines], chunksize=2)
    rows = [x for o in out for x in o[0]]
    cf = [x for o in out for x in o[1]]
    same = sum(o[2] for o in out)
    unm = sum(o[3].get("unmapped", 0) for o in out)
    return rows, cf, same, len(out), unm


# ------------------------------------------------------------------------------------------------- analysis

def _modal(acts):
    return Counter(acts).most_common(1)[0][0]


def _value(row, kind):
    """Chip value (bb) of an action at a call/fold choice against the actual holdings; None if not call/fold."""
    if row["c"] is None or row["to_call"] <= 0 or kind not in ("c", "f"):
        return None
    if kind == "f":
        return 0.0
    call = row["to_call"]
    return (row["c"] * (row["pot"] + call) - call) / row["bb"]


def _cf_rows(rows):
    """Call/fold decisions where every condition's every repeat is call or fold (values defined for all)."""
    out = []
    for r in rows:
        if r["to_call"] <= 0 or r["c"] is None:
            continue
        if all(k in ("c", "f") for cond in CONDITIONS for k in r["res"][cond]["acts"]):
            out.append(r)
    return out


def _mean_value(r, cond):
    return mean(_value(r, k) for k in r["res"][cond]["acts"])


def _best(r):
    return max(_value(r, "c"), 0.0)


def analyse(rows, cf, same, n_t, unmapped) -> dict:
    out = {"tournaments": n_t, "replays_identical": same, "unmapped_equity_calls": unmapped,
           "probed_decisions": len(rows)}
    # agreement and action shifts, all probed decisions
    agree = {}
    for cond in CONDITIONS[1:]:
        g = defaultdict(list)
        for r in rows:
            kind = "facing bet" if r["to_call"] > 0 else "no bet to call"
            g[(kind, r["street"])].append(_modal(r["res"]["A"]["acts"]) == _modal(r["res"][cond]["acts"]))
            g[("all", -1)].append(_modal(r["res"]["A"]["acts"]) == _modal(r["res"][cond]["acts"]))
        agree[cond] = {f"{k[0]}|{k[1]}": {"n": len(v), "agree": r4(mean(v))} for k, v in sorted(g.items(), key=str)}
    out["modal_action_agreement_with_A"] = agree
    freq = {}
    for cond in CONDITIONS:
        c = Counter(k for r in rows if r["to_call"] > 0 for k in r["res"][cond]["acts"])
        tot = sum(c.values()) or 1
        freq[cond] = {k: r4(v / tot) for k, v in sorted(c.items())}
    out["facing_bet_action_frequencies"] = freq
    # chip value at call/fold choices
    cfr = _cf_rows(rows)
    cl = defaultdict(list)
    for r in cfr:
        cl[tuple(r["cluster"])].append(r)
    val = {"n": len(cfr)}
    for cond in CONDITIONS:
        val[cond] = {"mean_value_bb": r4(mean(_mean_value(r, cond) for r in cfr)),
                     "mean_regret_bb": r4(mean(_best(r) - _mean_value(r, cond) for r in cfr))}
    for a, b, label in (("A", "C_all", "behaviour_value_A_minus_C_all"), ("A", "C_hand", "this_hand_value_A_minus_C_hand"),
                        ("B", "A", "oracle_gap_B_minus_A"), ("B", "B0", "statistics_value_given_cards_B_minus_B0"),
                        ("C_hand", "C_all", "history_value_C_hand_minus_C_all")):
        stat = (lambda xs, a=a, b=b: mean(_mean_value(r, a) - _mean_value(r, b) for r in xs))
        val[label] = {"mean_bb": r4(stat(cfr)), "ci": boot_ci(cl, stat)}
    out["call_fold_value"] = val
    # where value is lost: oracle gap by strata
    keys = {"street": lambda r: r["street"], "price": lambda r: price_bucket(r["to_call"] / (r["pot"] + r["to_call"])),
            "opponents": lambda r: opp_bucket(r["n_opp"]), "facing_allin": lambda r: bool(r["facing_allin"])}
    strata = {}
    for kn, kf in keys.items():
        g = defaultdict(list)
        for r in cfr:
            g[kf(r)].append(r)
        strata[kn] = {str(k): {"n": len(v),
                               "oracle_gap_bb": r4(mean(_mean_value(r, "B") - _mean_value(r, "A") for r in v)),
                               "behaviour_value_bb": r4(mean(_mean_value(r, "A") - _mean_value(r, "C_all") for r in v)),
                               "regret_A_bb": r4(mean(_best(r) - _mean_value(r, "A") for r in v)),
                               "A_calls_B_folds": r4(mean(_modal(r["res"]["A"]["acts"]) == "c"
                                                          and _modal(r["res"]["B"]["acts"]) == "f" for r in v)),
                               "A_folds_B_calls": r4(mean(_modal(r["res"]["A"]["acts"]) == "f"
                                                          and _modal(r["res"]["B"]["acts"]) == "c" for r in v))}
                      for k, v in sorted(g.items(), key=lambda kv: str(kv[0]))}
    out["call_fold_strata"] = strata
    # equity estimates vs truth per condition
    eqs = {}
    for cond in CONDITIONS:
        xs = [(r["res"][cond]["eq"], r["c"]) for r in rows if r["to_call"] > 0 and r["res"][cond]["eq"] is not None
              and r["c"] is not None]
        eqs[cond] = {"n": len(xs), "bias": r4(mean(e - c for e, c in xs)), "mae": r4(mean(abs(e - c) for e, c in xs))}
    out["equity_vs_truth_facing_bet"] = eqs
    cal = [r["calibration"] for r in rows if r.get("calibration")]
    out["range_calibration"] = {k: {"nll": r4(mean(c[k][0] for c in cal)), "cov80": r4(mean(c[k][1] for c in cal))}
                                for k in ("A", "C_hand", "C_all")} if cal else None
    # counterfactuals
    cfo = {}
    for name, expect in (("size", "larger bet -> lower equity if size were read (L1.1 is expected to ignore size)"),
                         ("line", "check-raise -> lower equity than check-call"),
                         ("history", "aggressive history -> higher equity (wider betting range)")):
        xs = [x["res"][name] for x in cf if name in x["res"] and x["res"][name][0]["eq"] is not None
              and x["res"][name][1]["eq"] is not None]
        if not xs:
            cfo[name] = {"n": 0}
            continue
        d = [b["eq"] - a["eq"] for a, b in xs]
        cfo[name] = {"n": len(xs), "expected": expect, "mean_eq_change": r4(mean(d)),
                     "share_changed": r4(mean(abs(v) > 1e-9 for v in d)),
                     "share_lower": r4(mean(v < -1e-9 for v in d)), "share_higher": r4(mean(v > 1e-9 for v in d)),
                     "action_changed": r4(mean(a["act"] != b["act"] for a, b in xs))}
    out["behavioural_counterfactuals"] = cfo
    rd = [x for r in rows for x in r.get("reader", []) if "error" not in x]
    if any("reader" in r for r in rows):
        errs = sum(1 for r in rows for x in r.get("reader", []) if "error" in x)
        sr = [x for x in rd if "strength" in x]
        na = [x for x in rd if "next_action" in x]
        rg = [x for x in rd if "range_nll" in x]
        base = Counter(x["next_action"] for x in na)
        tot = sum(base.values()) or 1
        out["reader"] = {
            "errors": errs, "range": {"n": len(rg), "nll": r4(mean(x["range_nll"] for x in rg)),
                                      "cov80": r4(mean(x["range_cov80"] for x in rg))},
            "strength": {"n": len(sr), "brier": r4(mean((x["strength"] - x["strength_truth"]) ** 2 for x in sr)),
                         "brier_constant_baseline": r4(mean((mean(y["strength_truth"] for y in sr) - x["strength_truth"]) ** 2
                                                            for x in sr)) if sr else None},
            "next_action": {"n": len(na), "nll": r4(mean(x["next_action_nll"] for x in na)),
                            "nll_marginal_baseline": r4(mean(-math.log(base[x["next_action"]] / tot) for x in na))
                            if na else None}}
    out["structural"] = {
        "bet_size": "L1.1's range model reads raise vs call only; bet amounts never enter its ranges or statistics",
        "showdown_tendency": "cards shown at showdown are not read (only whether the player went to showdown)",
        "recent_change": "statistics are cumulative counts with no recency weighting"}
    return out


# ------------------------------------------------------------------------------- our own sizing, read from outside

def own_sizing(run_dirs: list, spec: str) -> dict:
    """How much L1.1's post-flop bet size reveals about its hand: P(hand kind | size bucket) and the mutual
    information between size bucket and hand kind (bits), from every post-flop bet it made (sizing.collect)."""
    from . import sizing
    rows = []
    for d in run_dirs:
        r, _n = sizing.collect(d, [spec])
        rows += r
    joint = Counter((r["bucket"], r["kind"]) for r in rows)
    n = sum(joint.values())
    if not n:
        return {"n": 0}
    pb = Counter(r["bucket"] for r in rows)
    pk = Counter(r["kind"] for r in rows)
    mi = sum(v / n * math.log2((v / n) / ((pb[b] / n) * (pk[k] / n))) for (b, k), v in joint.items())
    hk = -sum(v / n * math.log2(v / n) for v in pk.values())
    weak = {b: r4(sum(joint[(b, k)] for k in ("air", "draw")) / pb[b]) for b in pb}
    return {"bets": n, "mutual_information_bits": r4(mi), "hand_kind_entropy_bits": r4(hk),
            "share_of_uncertainty_revealed": r4(mi / hk if hk else 0),
            "p_kind_given_size": {b: {k: r4(joint[(b, k)] / pb[b]) for k in sorted(pk)} for b in sorted(pb)},
            "p_air_or_draw_given_size": weak, "size_share": {b: r4(v / n) for b, v in sorted(pb.items())}}


# ------------------------------------------------------------------- does L1.1 predict what opponents will do next?

def fold_prediction(run_dir: str, spec: str) -> dict:
    """L1.1's prediction of its opponents' next action, read from its own records: when it bets post-flop with nothing
    to call it estimates the chance its opponent folds (`fold_est`, from the opponent's fold-to-bet history). Scored
    against what that opponent actually did next (heads-up pots, where the prediction is about one player). Compared
    with the population prior L1.1 would use with no history (0.45) and with the observed base rate."""
    rows = []
    with gzip.open(os.path.join(run_dir, "records.jsonl.gz"), "rt") as f:
        for ln in f:
            rec = json.loads(ln)
            hands = {hd["h"]: hd for hd in rec["history"]["hands"]}
            for d in rec["decisions"]:
                w = d.get("why") or {}
                if (rec["lineup"][d["e"]] != spec or d["street"] == 0 or d["to_call"] != 0 or d["action"][0] != "r"
                        or not isinstance(w, dict) or "fold_est" not in w):
                    continue
                hd = hands[d["h"]]
                folded = {a[1] for a in hd["actions"][:d["k"]] if a[2] == "f"}
                opps = [i for i in range(len(hd["seats"])) if i != d["seat"] and i not in folded]
                if len(opps) != 1:
                    continue
                nxt = next((a[2] for a in hd["actions"][d["k"] + 1:] if a[1] == opps[0]), None)
                if nxt is None:
                    continue
                rows.append({"cluster": (rec["t"], rec["rotation"]), "p": w["fold_est"], "y": 1.0 if nxt == "f" else 0.0})
    if not rows:
        return {"n": 0}
    base = mean(x["y"] for x in rows)
    cl = defaultdict(list)
    for x in rows:
        cl[x["cluster"]].append(x)
    brier = lambda xs, f: mean((f(x) - x["y"]) ** 2 for x in xs)  # noqa: E731
    bins = defaultdict(list)
    for x in rows:
        bins[round(min(0.95, x["p"]) * 10) / 10].append(x)
    return {"n": len(rows), "fold_rate": r4(base), "mean_prediction": r4(mean(x["p"] for x in rows)),
            "brier_L1": r4(brier(rows, lambda x: x["p"])), "brier_prior_0.45": r4(brier(rows, lambda x: 0.45)),
            "brier_base_rate": r4(brier(rows, lambda x: base)),
            "skill_vs_prior_ci": boot_ci(cl, lambda xs: brier(xs, lambda x: 0.45) - brier(xs, lambda x: x["p"])),
            "skill_vs_base_rate_ci": boot_ci(cl, lambda xs: brier(xs, lambda x: base) - brier(xs, lambda x: x["p"])),
            "calibration": {f"{k:.1f}": {"n": len(v), "pred": r4(mean(x["p"] for x in v)), "actual": r4(mean(x["y"] for x in v))}
                            for k, v in sorted(bins.items())}}


def pooled(row_files: dict) -> dict:
    """Pre-registered pooled numbers over populations: {population: hiit rows .jsonl.gz} -> paired value contrasts
    with 95% bootstrap over (population, block)."""
    rows = []
    for pop, path in row_files.items():
        with gzip.open(path, "rt") as f:
            for ln in f:
                x = json.loads(ln)
                x["cluster"] = [pop] + list(x["cluster"])
                rows.append(x)
    cfr = _cf_rows(rows)
    cl = defaultdict(list)
    for r in cfr:
        cl[tuple(r["cluster"][:2])].append(r)
    out = {"n": len(cfr)}
    for a, b, label in (("A", "C_all", "behaviour_value"), ("A", "C_hand", "this_hand_value"), ("B", "A", "oracle_gap"),
                        ("C_hand", "C_all", "player_tendency_value")):
        stat = (lambda xs, a=a, b=b: mean(_mean_value(r, a) - _mean_value(r, b) for r in xs))
        out[label] = {"mean_bb": r4(stat(cfr)), "ci": boot_ci(cl, stat)}
    return out
