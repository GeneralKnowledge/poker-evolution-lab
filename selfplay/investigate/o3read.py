"""O3-read: do an opponent's bet sizes and line tell us their hand? (read-only; L1.1 is never changed)

PUB (seed 9943) showed L1.1's ranges ignore bet size (0% of size counterfactuals move its equity) and nearly ignore
check-raise vs check-call, and that its ranges score worse log loss than "any two cards". This module asks whether a
simple likelihood reader that DOES use size and line reads opponents better, and how much of any gain is size and
line rather than plain action type. Nothing here enters a decision.

Reader (one per information level, all with the same machinery):
  prior       uniform over live combos
  P           preflop action only (likelihood over starting-strength deciles)
  T           + post-flop action type (check / call / bet / raise) per street
  TS          + bet / raise size bucket (small < 0.6 pot, medium <= 0.9, big, all-in) and call price bucket
  TSL         + line (initiative from the previous street, check-raise)
Each post-flop action multiplies a combo's weight by LR(class | cell) = P(class | cell) / P(class | street), where
class = the combo's hand class on the board at that street (air, draw, weak pair, top pair or overpair, two pair /
trips, straight or better). Preflop: LR(decile | preflop cell). Tables are counts from the actual holdings of every
non-L1.1 player in the fit records (dev seeds only), smoothed toward the street base rate.

Scored at L1.1's own call/fold decisions facing a post-flop bet (fresh dev seed), for every opponent still in:
log loss and 80% coverage of the actual holding, and our equity against the reader's ranges vs the true equity
against the actual holdings. Compared paired on the same rows with L1.1's own stated ranges (widths/keeps from its
decision record, made explicit as in O1/PUB). A threshold-swap value (call iff reader equity >= L1.1's required
equity; chip value against the actual holdings) is reported as an indication only: it ignores raises and later
streets.
"""
from __future__ import annotations

import gzip
import json
import math
import multiprocessing as mp
import os
import random
from collections import defaultdict

from poker.reads import ranges as R
from poker.strategy.cards import DECK
from poker.strategy.fasteval import ID, ev
from poker.strategy.ranges import combos_by_strength
from sng.engine import derive

from ..detect import walk
from .common import BOARD_N, boot_ci, mean, r4, true_equity
from .rangecal import _index, _score, l1_range
from .sizing import _draw

REF = "e1b_hu_sc"
LEVELS = ("P", "T", "TS", "TSL")
CLASSES = ("air", "draw", "weakpair", "toppair", "strong", "monster")
SMOOTH = 20.0
_COMBOS = None
_DECILE = None
RANKS = "23456789TJQKA"


def _combos():
    global _COMBOS, _DECILE
    if _COMBOS is None:
        _COMBOS = [h for h, _ in R.combos()]
        order = combos_by_strength()
        pos = {frozenset(h): i for i, h in enumerate(order)}
        _DECILE = [min(9, pos[frozenset(h)] * 10 // len(order)) for h in _COMBOS]
    return _COMBOS, _DECILE


def hand_class(hole, board) -> str:
    """Six classes of a holding on a post-flop board (only strength the hole cards take part in counts)."""
    r = ev([ID[c] for c in list(hole) + list(board)])
    if r <= 1609:
        return "monster" if len(board) < 5 or r < ev([ID[c] for c in board]) else "air"
    if r <= 3325:
        hr = {c[0] for c in hole}
        br = [c[0] for c in board]
        if hole[0][0] == hole[1][0] or any(x in br for x in hr):
            return "strong"
    br = [RANKS.index(c[0]) for c in board]
    h = [RANKS.index(c[0]) for c in hole]
    if h[0] == h[1] and h[0] > max(br):
        return "toppair"
    if h[0] == h[1] or any(x in br for x in h):
        return "toppair" if max(br) in h else "weakpair"
    return "draw" if _draw(hole, board) else "air"


_CLS = {}


def _classes(board: tuple) -> list:
    """Hand class of every combo on this board (cached; combos that collide with the board get 'air')."""
    if board not in _CLS:
        if len(_CLS) > 4000:
            _CLS.clear()
        bs = set(board)
        _CLS[board] = [("air" if set(h) & bs else hand_class(h, list(board))) for h in _combos()[0]]
    return _CLS[board]


def _bucket(frac):
    return "small" if frac < 0.6 else "medium" if frac <= 0.9 else "big"


def events(hd: dict, upto: int | None = None) -> list:
    """Per action (street, seat, label, size, initiative, checkraise) with sizes in pot fractions."""
    acts = hd["actions"] if upto is None else hd["actions"][:upto]
    out = []
    last_agg = {}           # street -> seat of the last raiser
    checked = set()         # (street, seat) that checked this street
    raises_pre = defaultdict(int)
    raised_pre = 0
    for (k, (inv, sb, behind), after), (st, seat, kind, amt) in zip(walk(hd), hd["actions"]):
        if k >= len(acts):
            break
        to_call = max(sb) - sb[seat]
        pot = sum(inv)
        if st == 0:
            if kind == "r":
                lab = "open" if raised_pre == 0 else "3bet"
                raised_pre += 1
                raises_pre[seat] += 1
                last_agg[0] = seat
            elif kind == "c":
                lab = "check" if to_call == 0 else ("call_raise" if raised_pre else "limp")
            else:
                lab = "fold"
            out.append((0, seat, lab, None, False, False, k))
            continue
        if kind == "f":
            lab, size = "fold", None
        elif kind == "c" and to_call == 0:
            lab, size = "check", None
            checked.add((st, seat))
        elif kind == "c":
            lab = "call"
            put = min(behind[seat], to_call)
            frac = put / max(1, pot + put)
            size = "allin" if after == 0 else ("cheap" if frac < 0.25 else "mid" if frac <= 0.35 else "dear")
        else:
            lab = "bet" if to_call == 0 else "raise"
            put = min(behind[seat], amt - sb[seat])
            size = "allin" if after == 0 else _bucket((put - to_call) / max(1, pot + to_call))
            last_agg[st] = seat
        init = last_agg.get(st - 1) == seat
        cr = lab == "raise" and (st, seat) in checked
        out.append((st, seat, lab, size, init, cr, k))
    return out


def cell(e, level):
    st, _seat, lab, size, init, cr, _k = e
    if st == 0:
        return (0, lab)
    if level in ("P",):
        return None
    if level == "T":
        return (st, lab)
    if level == "TS":
        return (st, lab, size)
    return (st, lab, size, init, cr)


# ------------------------------------------------------------------------------------------------ fit

def _fit_rows(args):
    line, exclude = args
    rec = json.loads(line)
    out = []
    for hd in rec["history"]["hands"]:
        for e in events(hd):
            st, seat = e[0], e[1]
            if rec["lineup"][hd["entrants"][seat]] == exclude or e[2] == "fold":
                continue
            hole = hd["hole"][seat]
            if st == 0:
                cls = _combos()[1][_index()[frozenset(hole)]]
            else:
                cls = hand_class(hole, hd["board"][:BOARD_N[st]])
            out.append((st, [cell(e, lv) for lv in LEVELS], cls))
    return out


def fit(run_dirs: list, workers: int = 4, exclude: str | None = REF) -> dict:
    """Likelihood tables from every action of every player except `exclude` (the agent under study)."""
    lines = []
    for d in run_dirs:
        with gzip.open(os.path.join(d, "records.jsonl.gz"), "rt") as f:
            lines += f.readlines()
    with mp.get_context("fork").Pool(workers) as pool:
        res = pool.map(_fit_rows, [(ln, exclude) for ln in lines], chunksize=2)
    base = defaultdict(lambda: defaultdict(float))
    tab = {lv: defaultdict(lambda: defaultdict(float)) for lv in LEVELS}
    n = 0
    for rs in res:
        for st, cells, cls in rs:
            n += 1
            base[st][cls] += 1
            for lv, c in zip(LEVELS, cells):
                if c is not None:
                    tab[lv][repr(c)][cls] += 1
    return {"events": n, "sources": run_dirs,
            "base": {str(k): dict(v) for k, v in base.items()},
            "tables": {lv: {c: dict(v) for c, v in t.items()} for lv, t in tab.items()}}


class Reader:
    def __init__(self, model: dict):
        self.base = {}
        for st, cnt in model["base"].items():
            tot = sum(cnt.values())
            self.base[int(st)] = {k: v / tot for k, v in cnt.items()}
        self.base[0] = {d: 0.1 for d in range(10)}
        self.tab = model["tables"]

    def lr(self, level, c, st, cls):
        cnt = self.tab[level].get(repr(c))
        b = self.base[st].get(cls, 1e-3)
        if not cnt:
            return 1.0
        tot = sum(cnt.values())
        key = str(cls) if st == 0 else cls
        n = cnt.get(key, cnt.get(cls, 0.0))
        return ((n + SMOOTH * b) / (tot + SMOOTH)) / b

    def dist(self, level: str | None, evs: list, seat: int, board: list, dead: set) -> dict:
        combos, dec = _combos()
        live = [i for i, h in enumerate(combos) if not (set(h) & dead)]
        w = {i: 1.0 for i in live}
        if level is not None:
            cls_cache = {}
            for e in evs:
                if e[1] != seat or e[2] == "fold":
                    continue
                st = e[0]
                c = cell(e, level) if st > 0 else cell(e, "TSL")
                if c is None:
                    continue
                if st == 0:
                    for i in live:
                        w[i] *= self.lr(level, c, 0, dec[i])
                    continue
                if st not in cls_cache:
                    cls_cache[st] = _classes(tuple(board[:BOARD_N[st]]))
                lrs = {k: self.lr(level, c, st, k) for k in CLASSES}
                for i in live:
                    w[i] *= lrs[cls_cache[st][i]]
        tot = sum(w.values())
        return {i: v / tot for i, v in w.items()}


def range_equity(hole, board, dists: list, samples: int, rng: random.Random) -> float:
    """Our pot share against opponents drawn from their range distributions (independent, collisions redrawn)."""
    combos = _combos()[0]
    tables = []
    for d in dists:
        ks = list(d)
        cum, t = [], 0.0
        for k in ks:
            t += d[k]
            cum.append(t)
        tables.append((ks, cum, t))
    me = [ID[c] for c in hole]
    deck = [c for c in DECK if c not in set(hole) | set(board)]
    tot = n = 0
    import bisect
    while n < samples:
        used = set()
        opp = []
        ok = True
        for ks, cum, t in tables:
            for _ in range(20):
                h = combos[ks[min(len(ks) - 1, bisect.bisect_left(cum, rng.random() * t))]]
                if not (set(h) & used):
                    break
            else:
                ok = False
            used |= set(h)
            opp.append([ID[c] for c in h])
        if not ok:
            continue
        rest = [c for c in deck if c not in used]
        full = [ID[c] for c in board] + [ID[c] for c in rng.sample(rest, 5 - len(board))]
        sc = [ev(full + me)] + [ev(full + o) for o in opp]
        best = min(sc)
        if sc[0] == best:
            tot += 1.0 / sc.count(best)
        n += 1
    return tot / n


# ------------------------------------------------------------------------------------------------ score

_READER = None


def _score_rows(args):
    line, samples = args
    rec = json.loads(line)
    hands = {hd["h"]: hd for hd in rec["history"]["hands"]}
    idx = _index()
    out = []
    for d in rec["decisions"]:
        if rec["lineup"][d["e"]] != REF or d["street"] == 0 or d["to_call"] <= 0:
            continue
        w = d.get("why") or {}
        if not isinstance(w, dict) or "widths" not in w or "req" not in w:
            continue
        hd = hands[d["h"]]
        seat, k = d["seat"], d["k"]
        board = hd["board"][:BOARD_N[d["street"]]]
        folded = {a[1] for a in hd["actions"][:k] if a[2] == "f"}
        live = sorted(i for i in range(len(hd["seats"])) if i != seat and i not in folded)
        if len(w["widths"]) != len(live):
            continue
        evs = events(hd, k)
        dead = set(hd["hole"][seat]) | set(board)
        keeps = w.get("keeps") or [None] * len(live)
        rng = random.Random(derive("p7-o3read/1", rec["seed"], rec["t"], rec["rotation"], d["h"], k))
        c = true_equity([tuple(hd["hole"][seat])] + [tuple(hd["hole"][s]) for s in live], board, 0, 4000, rng)
        dists = {"L1": [l1_range(w["widths"][i], keeps[i], board, dead) for i in range(len(live))],
                 "prior": [_READER.dist(None, evs, s, board, dead) for s in live]}
        for lv in LEVELS:
            dists[lv] = [_READER.dist(lv, evs, s, board, dead) for s in live]
        row = {"cluster": [rec["t"], rec["rotation"]], "street": d["street"], "n_opp": len(live), "c": c,
               "req": w["req"], "eq_stated": w.get("eq"), "act": d["action"][0], "to_call": d["to_call"],
               "pot": d["pot"], "bb": hd["bb"], "facing_allin": bool(d.get("facing_allin")),
               "agg": live.index(d["last_aggressor"]) if d.get("last_aggressor") in live else None, "r": {}}
        for name, ds in dists.items():
            sc = [_score(ds[i], idx[frozenset(hd["hole"][s])]) for i, s in enumerate(live)]
            eq = range_equity(hd["hole"][seat], board, ds, samples, random.Random(derive("p7-o3eq/1", rec["seed"],
                              rec["t"], rec["rotation"], d["h"], k)))
            row["r"][name] = {"nll": mean(x for x, _ in sc), "cov80": mean(float(b) for _, b in sc), "eq": eq,
                              "nll_agg": sc[row["agg"]][0] if row["agg"] is not None else None}
        out.append(row)
    return out


def score(run_dir: str, model: dict, samples: int = 600, workers: int = 4, out: str | None = None) -> list:
    global _READER
    _READER = Reader(model)
    with gzip.open(os.path.join(run_dir, "records.jsonl.gz"), "rt") as f:
        lines = f.readlines()
    with mp.get_context("fork").Pool(workers) as pool:
        res = pool.map(_score_rows, [(ln, samples) for ln in lines], chunksize=1)
    rows = [r for rs in res for r in rs]
    if out:
        with gzip.open(out, "wt") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
    return rows


def _value_bb(r, eq):
    """Threshold-swap chip value: call iff eq >= req; value against the actual holdings, in bb (fold = 0)."""
    if eq < r["req"]:
        return 0.0
    return (r["c"] * (r["pot"] + r["to_call"]) - r["to_call"]) / r["bb"]


def analyse(rows: list) -> dict:
    names = ["prior", "L1"] + list(LEVELS)
    out = {"n": len(rows)}

    def block(rs):
        cl = defaultdict(list)
        for r in rs:
            cl[tuple(r["cluster"])].append(r)
        res = {"n": len(rs)}
        for nm in names:
            res[nm] = {"nll": r4(mean(r["r"][nm]["nll"] for r in rs)), "cov80": r4(mean(r["r"][nm]["cov80"] for r in rs)),
                       "eq_bias": r4(mean(r["r"][nm]["eq"] - r["c"] for r in rs)),
                       "eq_mae": r4(mean(abs(r["r"][nm]["eq"] - r["c"]) for r in rs)),
                       "value_bb": r4(mean(_value_bb(r, r["r"][nm]["eq"]) for r in rs))}
        for nm in names:
            if nm == "L1":
                continue
            res[nm]["vs_L1"] = {
                "nll": [r4(mean(r["r"][nm]["nll"] - r["r"]["L1"]["nll"] for r in rs)),
                        boot_ci(cl, lambda x: mean(r["r"][nm]["nll"] - r["r"]["L1"]["nll"] for r in x), 400)],
                "eq_mae": [r4(mean(abs(r["r"][nm]["eq"] - r["c"]) - abs(r["r"]["L1"]["eq"] - r["c"]) for r in rs)),
                           boot_ci(cl, lambda x: mean(abs(r["r"][nm]["eq"] - r["c"]) - abs(r["r"]["L1"]["eq"] - r["c"])
                                                      for r in x), 400)],
                "value_bb": [r4(mean(_value_bb(r, r["r"][nm]["eq"]) - _value_bb(r, r["r"]["L1"]["eq"]) for r in rs)),
                             boot_ci(cl, lambda x: mean(_value_bb(r, r["r"][nm]["eq"]) - _value_bb(r, r["r"]["L1"]["eq"])
                                                        for r in x), 400)]}
        for a, b in (("TS", "T"), ("TSL", "TS"), ("T", "P")):
            res[f"{a}_minus_{b}"] = {
                "nll": [r4(mean(r["r"][a]["nll"] - r["r"][b]["nll"] for r in rs)),
                        boot_ci(cl, lambda x: mean(r["r"][a]["nll"] - r["r"][b]["nll"] for r in x), 400)],
                "eq_mae": [r4(mean(abs(r["r"][a]["eq"] - r["c"]) - abs(r["r"][b]["eq"] - r["c"]) for r in rs)),
                           boot_ci(cl, lambda x: mean(abs(r["r"][a]["eq"] - r["c"]) - abs(r["r"][b]["eq"] - r["c"])
                                                      for r in x), 400)]}
        return res

    out["all"] = block(rows)
    out["by_street"] = {s: block([r for r in rows if r["street"] == s]) for s in (1, 2, 3)}
    out["heads_up"] = block([r for r in rows if r["n_opp"] == 1])
    out["facing_allin"] = block([r for r in rows if r["facing_allin"]])
    out["not_allin"] = block([r for r in rows if not r["facing_allin"]])
    return out
