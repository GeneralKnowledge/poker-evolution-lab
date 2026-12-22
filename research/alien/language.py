"""Alien dev experiment AX3: opponent behaviour as a language (hypothesis H-A, user 22 Dec 19:25).

Question: does the grammar of a player's actions (the order of their own actions this hand, what they did on the
previous street, check-then-raise, the size they chose last time, how the previous hand ended for them) predict
(a) their next action and (b) their hidden strength when they bet or raise, beyond what conventional opponent
modelling already uses?

Four feature sets, nested, one multinomial logistic model each (scikit-learn, research only), fitted on fit
tournaments and scored on check tournaments of the discovery records (data.split_of):
  S    situation only: street, facing a bet, price, players in the hand, position, depth band, stage, raises
  SH   + conventional player statistics, running from the tournament so far (VPIP, PFR, post-flop aggression,
       fold to a post-flop bet, hands seen); the kind of input L1.1's own opponent model has (agent_view in HIIT)
  SG   + grammar: this hand's sequence and the previous hand's ending, no player statistics
  SHG  both
Gain = log loss of S minus the set's log loss (nats per decision), 95% interval over tournament blocks. The H-A
claim is about SHG - SH: what the grammar adds to the conventional read. Targets: next action (f, c, r as HIIT
scores it) at every opponent decision; strength class (data.strength) at every opponent bet or raise, where the
action and its size are inputs to every set.

    pip install scikit-learn
    python -m research.alien.language --data /mnt/project-files/poker-p7/o2-9942 --out results/alien/ax3
"""
from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict

import numpy as np

from .data import STAGES, TOKENS, load, split_of

KIND = {"F": "f", "X": "c", "C": "c", "S": "r", "L": "r", "A": "r"}
SETS = ("S", "SH", "SG", "SHG")


def _b(x, cuts):
    for i, c in enumerate(cuts):
        if x < c:
            return i
    return len(cuts)


def features(cols: dict, exclude=("e1b_hu_sc",)):
    """One feature dict per opponent decision (situation / stats / grammar parts kept apart), in table order."""
    order = np.lexsort((cols["k"], cols["h"], cols["rot"], cols["t"], cols["pop"]))
    tok = [TOKENS[i] for i in cols["token"]]
    # running per-session statistics (before the current hand) and per-hand sequences
    stats = defaultdict(lambda: {"hands": 0, "vpip": 0, "pfr": 0, "agg": 0, "pas": 0, "fb": 0, "fbn": 0, "cur": None,
                                 "cv": False, "cp": False, "line_prev": "-", "line": []})
    hand_seq: dict = {}
    rows, meta = [], []
    for i in order:
        sess = (cols["pop"][i], cols["t"][i], cols["rot"][i], cols["e"][i])
        st = stats[sess]
        h = cols["h"][i]
        if st["cur"] != h:  # close the previous hand of this player
            if st["cur"] is not None:
                st["hands"] += 1
                st["vpip"] += st["cv"]
                st["pfr"] += st["cp"]
                st["line_prev"] = "".join(st["line"][-2:]) or "-"
            st["cur"], st["cv"], st["cp"], st["line"] = h, False, False, []
        hk = (cols["pop"][i], cols["t"][i], cols["rot"][i], h)
        seq = hand_seq.setdefault(hk, [])
        street, facing, t = int(cols["street"][i]), int(cols["facing"][i]), tok[i]
        spec = cols["spec"][i]
        if spec not in exclude:
            own = [(s, x) for (e, s, x, _z) in seq if e == cols["e"][i]]
            own_now = [x for s, x in own if s == street]
            own_prev = [x for s, x in own if s == street - 1]
            aggs = [(e, s, x, z) for (e, s, x, z) in seq if x in "SLA" and s == street]
            last_agg = aggs[-1] if aggs else None
            sit = {"st": street, "fc": facing, "pr": _b(cols["price"][i], (0.01, 0.2, 0.3, 0.4)),
                   "n": min(int(cols["n_in"][i]), 4), "pos": int(cols["pos"][i]), "d": int(cols["depth"][i]),
                   "sg": STAGES[int(cols["stage"][i])], "ra": min(int(cols["raises"][i]), 2)}
            sit["st_fc"] = f"{street}{facing}"
            sit["st_fc_pr"] = f"{street}{facing}{sit['pr']}"
            sit["fc_n"] = f"{facing}{sit['n']}"
            hn = st["hands"]
            vp = (st["vpip"] + 5 * 0.3) / (hn + 5)
            pf = (st["pfr"] + 5 * 0.15) / (hn + 5)
            ag = (st["agg"] + 3 * 0.4) / (st["agg"] + st["pas"] + 3)
            fb = (st["fb"] + 3 * 0.45) / (st["fbn"] + 3)
            hud = {"vp": _b(vp, (0.15, 0.25, 0.35, 0.5)), "pf": _b(pf, (0.08, 0.15, 0.25, 0.4)),
                   "ag": _b(ag, (0.25, 0.4, 0.55, 0.7)), "fb": _b(fb, (0.3, 0.45, 0.6)),
                   "hn": _b(hn, (10, 30, 60))}
            hud["ag_ctx"] = f"{hud['ag']}{street}{facing}"
            hud["fb_ctx"] = f"{hud['fb']}{street}{facing}"
            hud["vp_ctx"] = f"{hud['vp']}{street}{facing}"
            gram = {"own_now": "".join(own_now[-2:]) or "-", "own_prev": "".join(own_prev[-1:]) or "-",
                    "line": "".join(x for _s, x in own[-3:]) or "-",
                    "la": (("self" if last_agg[0] == cols["e"][i] else "other") + last_agg[2]) if last_agg else "-",
                    "las": _b(last_agg[3], (0.4, 0.75, 1.1)) if last_agg else -1,
                    "nagg": min(len(aggs), 3), "prevhand": st["line_prev"]}
            gram["xr"] = f"{gram['own_now']}{facing}{street}"
            gram["line_st"] = f"{gram['line']}|{street}{facing}"
            gram["la_las"] = f"{gram['la']}{gram['las']}{street}"
            rows.append((sit, hud, gram))
            meta.append(i)
        # update after the decision
        seq.append((cols["e"][i], street, t, float(cols["size_frac"][i])))
        st["line"].append(t)
        if street == 0 and t in "CSLA":
            st["cv"] = True
        if street == 0 and t in "SLA":
            st["cp"] = True
        if street > 0:
            if t in "SLA":
                st["agg"] += 1
            elif t == "C":
                st["pas"] += 1
            if facing:
                st["fbn"] += 1
                st["fb"] += t == "F"
    return rows, np.array(meta)


def _dicts(rows, which, extra=None):
    out = []
    for j, (sit, hud, gram) in enumerate(rows):
        d = {f"s.{k}={v}": 1 for k, v in sit.items()}
        if "H" in which:
            d.update({f"h.{k}={v}": 1 for k, v in hud.items()})
        if "G" in which:
            d.update({f"g.{k}={v}": 1 for k, v in gram.items()})
        if extra is not None:
            d.update(extra[j])
        out.append(d)
    return out


def _boot(diff, blocks, reps=1000, seed=7):
    pos = defaultdict(list)
    for i, b in enumerate(blocks):
        pos[b].append(i)
    keys = sorted(pos)
    bd = np.array([diff[pos[k]].sum() for k in keys])
    bc = np.array([len(pos[k]) for k in keys])
    rng = np.random.default_rng(seed)
    v = sorted(bd[j].sum() / bc[j].sum() for j in (rng.integers(0, len(keys), len(keys)) for _ in range(reps)))
    return [round(float(bd.sum() / bc.sum()), 4), round(float(v[25]), 4), round(float(v[974]), 4)]


def evaluate(rows, y, fit, blocks, groups, extra=None, C=0.5):
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.linear_model import LogisticRegression
    nll = {}
    for which in SETS:
        dv = DictVectorizer()
        X = dv.fit_transform(_dicts(rows, which, extra))
        m = LogisticRegression(C=C, max_iter=300)
        m.fit(X[fit], y[fit])
        p = m.predict_proba(X[~fit])
        cls = list(m.classes_)
        nll[which] = -np.log(np.clip(p[np.arange((~fit).sum()), [cls.index(v) for v in y[~fit]]], 1e-9, 1))
        print(which, X.shape[1], round(float(nll[which].mean()), 4), flush=True)
    b = blocks[~fit]
    res = {"n_fit": int(fit.sum()), "n_check": int((~fit).sum()),
           "nll": {k: round(float(v.mean()), 4) for k, v in nll.items()},
           "gain_vs_S": {k: _boot(nll["S"] - nll[k], b) for k in SETS[1:]},
           "grammar_beyond_stats": _boot(nll["SH"] - nll["SHG"], b),
           "stats_beyond_grammar": _boot(nll["SG"] - nll["SHG"], b), "by_group": {}}
    for gname, garr in groups.items():
        g = garr[~fit]
        for name in sorted(set(g)):
            mk = g == name
            res["by_group"][f"{gname}:{name}"] = {
                "n": int(mk.sum()), "grammar_beyond_stats": _boot((nll["SH"] - nll["SHG"])[mk], b[mk]),
                "stats_beyond_S": _boot((nll["S"] - nll["SH"])[mk], b[mk])}
    return res


def run(data, out, cache):
    cols = load(data, cache)
    rows, idx = features(cols)
    fit = np.array([split_of(t) == "fit" for t in cols["t"][idx]])
    blocks = cols["t"][idx]
    res = {}
    # (a) next action at every opponent decision
    y = np.array([KIND[TOKENS[i]] for i in cols["token"][idx]])
    grp = {"street": np.array([f"{min(s, 1)}{f}" for s, f in zip(cols["street"][idx], cols["facing"][idx])]),
           "pop": cols["pop"][idx]}
    print("next action", len(y), flush=True)
    res["next_action"] = evaluate(rows, y, fit, blocks, grp)
    # (b) hidden strength at every opponent bet or raise; the action and its size are inputs to every set
    ag = np.isin(cols["token"][idx], [3, 4, 5])
    rows_b = [rows[j] for j in np.where(ag)[0]]
    ii = idx[ag]
    extra = [{f"a.tok={TOKENS[cols['token'][i]]}{cols['street'][i]}": 1,
              f"a.size={_b(cols['size_frac'][i], (0.4, 0.75, 1.1))}{min(cols['street'][i], 1)}": 1} for i in ii]
    yb = cols["strength"][ii].astype(int)
    grp_b = {"street": np.array([f"{min(s, 1)}" for s in cols["street"][ii]]), "pop": cols["pop"][ii]}
    print("strength", len(yb), flush=True)
    res["strength_when_aggressive"] = evaluate(rows_b, yb, fit[ag], blocks[ag], grp_b, extra)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "ax3_language.json"), "w") as f:
        json.dump(res, f, indent=1)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", default="results/alien/ax3")
    ap.add_argument("--cache", default="/tmp/alien_o2_9942.npz")
    a = ap.parse_args()
    r = run(a.data, a.out, a.cache)
    for k, v in r.items():
        print(k, json.dumps({x: v[x] for x in ("nll", "gain_vs_S", "grammar_beyond_stats", "stats_beyond_grammar",
                                               "by_group")}))
