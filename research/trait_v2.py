"""Trait observer v2: generate mixed-trait players, play several SNGs each, collect public reads, fit, evaluate.
Pre-registration: experiments/trait_v2_prereg.md. Dev seeds for fit / tune; held-out only with --heldout.

    PYTHONPATH=. python research/trait_v2.py collect --seed 87 --groups 100 --out results/trait_v2_collect_87.json
    PYTHONPATH=. python research/trait_v2.py fit --inputs results/trait_v2_collect_8{7,8,9}.json --out results/trait_v2_tables.json
    PYTHONPATH=. python research/trait_v2.py eval --input results/trait_v2_collect_90.json --tables results/trait_v2_tables.json --out ...

A group = two mixed-trait players, their trait-free twins, one competent player and the observer (L1.1 reference)
play SESSIONS tournaments together; the same agent instances carry over (a player keeps its traits and state).
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import defaultdict
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.agents import archetypes as AR  # noqa: E402
from poker.agents.genome import STARTING_STYLES, to_params  # noqa: E402
from poker.reads import traits_v2 as T  # noqa: E402
from research import m3_archetype_discovery as D  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive, play_tournament  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402

SESSIONS = 5
TRAIN_BASES = ("tight", "aggressive", "bluffer")
HELDOUT_BASES = ("positional", "adaptive")
HELDOUT_PAIRS = (("fear", "fit_or_fold"), ("overconfidence", "sunk_cost"), ("concealment", "fear"),
                 ("tilt", "ace_attachment"))
STATE_PARAMS = {"tilt": {"trigger_bb": 25, "hands": 30}, "fear": {"trigger_bb": 30, "hands": 25},
                "overconfidence": {"trigger_bb": 20, "hands": 20}}
COMPETENT = D.COMPETENT
OBSERVER = "e1b_hu_sc"
TRUTH_THR = 0.3


def has_heldout_pair(ts) -> bool:
    return any(a in ts and b in ts for a, b in HELDOUT_PAIRS)


def draw_mix(rng: random.Random, heldout: bool):
    if heldout:
        base = rng.choice(HELDOUT_BASES)
        pair = list(rng.choice(HELDOUT_PAIRS))
        extra = rng.sample([t for t in T.TRAITS if t not in pair], rng.randint(0, 2))
        ts = pair + extra
    else:
        base = rng.choice(TRAIN_BASES)
        while True:
            ts = rng.sample(T.TRAITS, rng.randint(2, 4))
            if not has_heldout_pair(ts):
                break
    return base, {t: round(rng.uniform(0.2, 0.8), 3) for t in ts}


class Mix(AR.Archetype):
    """Archetype with a generated trait mix; counts trigger situations (`_fire` calls) for the evidence gate."""

    def _load(self, profile):
        base, strengths = profile
        self.profile = self.mode = "mix"
        self.genome = dict(STARTING_STYLES[base])
        self.p = {**self.DEFAULTS, **to_params(self.genome)}
        self.strength = {t: strengths.get(t, 0.0) for t in AR.TRAITS}
        self.params = {t: {**AR.DEFAULT_STATE, **STATE_PARAMS[t]} for t in STATE_PARAMS}
        self.traits = {"base_style": base, "strength": dict(self.strength)}
        self.opps = getattr(self, "opps", {})

    def _fire(self, trait, obs):
        self.opps[trait] = self.opps.get(trait, 0) + 1
        return super()._fire(trait, obs)


class Rec(D.Recorder):
    def new_hand(self, seat, n):
        super().new_hand(seat, n)
        self.inner.new_hand(seat, n)


def one(job):
    seed, g, heldout, preset = job
    cfg = PRESETS[preset]
    rng = random.Random(f"trait-v2-mix/{seed}/{g}/{int(heldout)}")
    mixes = [draw_mix(rng, heldout) for _ in range(2)]
    comp = rng.choice(COMPETENT)
    lineup = [OBSERVER, "A", "A0", "B", "B0", comp]
    agents = [make(OBSERVER, derive("trait-v2-agent/1", seed, g, 0, 0) % (2**31))]
    for k, (base, st) in enumerate(mixes):
        a = Mix(derive("trait-v2-agent/1", seed, g, 0, 1 + 2 * k) % (2**31), (base, st))
        tw = Mix(derive("trait-v2-agent/1", seed, g, 0, 2 + 2 * k) % (2**31), (base, {}))
        agents += [a, tw]
    agents.append(make(comp, derive("trait-v2-agent/1", seed, g, 0, 5) % (2**31)))
    rec = Rec(agents[0])
    seq = [rec] + agents[1:]
    col = T.Collector()
    names = [f"P{e + 1}" for e in range(6)]
    per_session = {n: [] for n in names[1:]}
    v1 = {n: None for n in names[1:]}
    hands = {n: 0 for n in names[1:]}
    for s in range(SESSIONS):
        rec.results = []
        play_tournament(seq, seating_for(s % 6, 6), cfg, seed, g, s)
        for res in rec.results:
            col.update(res)
            for n in res.players:
                if n in hands:
                    hands[n] += 1
        cnt = D.counts(rec.results, names[1:])
        for n in names[1:]:
            per_session[n].append(col.snapshot(n))
            v1[n] = cnt[n] if v1[n] is None else D.add(v1[n], cnt[n])
    rows = []
    for e, n in enumerate(names[1:], start=1):
        a = agents[e]
        kind = {"A": "mix", "B": "mix", "A0": "twin", "B0": "twin"}.get(lineup[e], "competent")
        st = dict(a.traits["strength"]) if kind != "competent" else {}
        rows.append({"group": g, "kind": kind, "spec": lineup[e] if kind != "competent" else comp,
                     "base": a.traits["base_style"] if kind != "competent" else comp,
                     "strength": {t: v for t, v in st.items() if v > 0 and t in T.TRAITS},
                     "opps": dict(getattr(a, "opps", {})), "hands": hands[n],
                     "snaps": per_session[n], "v1": v1[n]})
    return rows


def collect(a):
    check_seed(a.seed, allow_confirm=a.heldout)
    if a.seed >= 500 and not a.heldout:
        raise SystemExit("confirmation seeds need --heldout")
    rows = []
    with Pool(a.workers) as p:
        for r in p.imap_unordered(one, [(a.seed, g, a.heldout, a.preset) for g in range(a.groups)]):
            rows += r
    json.dump({"seed": a.seed, "heldout": a.heldout, "groups": a.groups, "sessions": SESSIONS,
               "preset": a.preset, "rows": rows}, open(a.out, "w"))
    print(len(rows), "players")


def fit_cmd(a):
    players = []
    for f in a.inputs:
        d = json.load(open(f))
        assert not d["heldout"], "never fit on held-out data"
        for r in d["rows"]:
            players.append({"snap": r["snaps"][-1], "strength": r["strength"]})
    tables = T.fit(players, ridge=a.ridge)
    json.dump({"inputs": a.inputs, "ridge": a.ridge, "tables": tables}, open(a.out, "w"), indent=0)
    print(len(players), "players,", len(tables), "cells")


# ------------------------------------------------------------------ evaluation
def auroc(scores, labels):
    pos = [s for s, l in zip(scores, labels) if l]
    neg = [s for s, l in zip(scores, labels) if not l]
    if not pos or not neg:
        return None
    wins = 0.0
    for p in pos:
        for q in neg:
            wins += 1.0 if p > q else 0.5 if p == q else 0.0
    return wins / (len(pos) * len(neg))


def ece(probs, labels, bins=10):
    tot = 0.0
    for b in range(bins):
        idx = [i for i, p in enumerate(probs) if b / bins <= p < (b + 1) / bins or (b == bins - 1 and p == 1)]
        if idx:
            tot += len(idx) * abs(sum(probs[i] for i in idx) / len(idx) - sum(labels[i] for i in idx) / len(idx))
    return tot / max(1, len(probs))


def style_feats(snap):
    c = snap["cells"]

    def rate(ev):
        h = sum(v[0] for k, v in c.items() if k.startswith(ev + "|"))
        n = sum(v[1] for k, v in c.items() if k.startswith(ev + "|"))
        return (h + 1) / (n + 2)
    vh, vn = snap["vpip"]
    return [(vh + 1) / (vn + 2), rate("pf_face_raise"), rate("flop_face"), rate("late_face"), rate("post_open"),
            rate("face_raise")]


def v1_scores(rows):
    """v1 z-flags on the accumulated counts, judged against the population (twins + competent) of the run."""
    base = D.pooled_base([{"pop": [r["v1"] for r in rows if r["kind"] != "mix"]}])
    out = []
    for r in rows:
        fl = D.flags(r["v1"], base)
        out.append({t: float(bool(fl.get(t))) for t in T.TRAITS})
    return out


def score(rows, tables, sessions, style_model, args):
    post = []
    for r in rows:
        snap = r["snaps"][sessions - 1]
        ps = T.posterior(snap, tables, prior0=args.prior0, temper=args.temper,
                         min_cell_players=args.min_cell_players)
        post.append({t: T.p_present(ps[t]) for t in T.TRAITS})
    style = [{t: float(m.predict_proba([style_feats(r["snaps"][sessions - 1])])[0][1]) if m else 0.0
              for t, m in style_model.items()} for r in rows]
    return post, style


def boot_diff(rows, a, b, labels_fn, traits, reps=1000, seed=0):
    """Paired bootstrap over players of pooled AUROC difference (score a - score b)."""
    rng = random.Random(seed)
    idx = list(range(len(rows)))
    out = []
    for _ in range(reps):
        sm = [rng.choice(idx) for _ in idx]
        sa, sb, lb = [], [], []
        for i in sm:
            for t in traits:
                sa.append(a[i][t] + 1e-6 * T.TRAITS.index(t))
                sb.append(b[i][t])
                lb.append(labels_fn(rows[i], t))
        x, y = auroc(sa, lb), auroc(sb, lb)
        if x is not None and y is not None:
            out.append(x - y)
    out.sort()
    return [round(out[int(0.025 * len(out))], 3), round(out[int(0.975 * len(out)) - 1], 3)]


def fit_style(train_files):
    from sklearn.linear_model import LogisticRegression
    X, Y = [], defaultdict(list)
    for f in train_files:
        for r in json.load(open(f))["rows"]:
            X.append(style_feats(r["snaps"][-1]))
            for t in T.TRAITS:
                Y[t].append(int(r["strength"].get(t, 0) >= TRUTH_THR))
    models = {}
    for t in T.TRAITS:
        models[t] = LogisticRegression(max_iter=1000).fit(X, Y[t]) if len(set(Y[t])) > 1 else None
    return models


def evaluate(a):
    d = json.load(open(a.input))
    if d["heldout"] and not a.heldout:
        raise SystemExit("held-out data needs --heldout")
    tables = json.load(open(a.tables))["tables"]
    style_model = fit_style(json.load(open(a.tables))["inputs"])
    rows = d["rows"]
    lab = lambda r, t: int(r["strength"].get(t, 0) >= TRUTH_THR)  # noqa: E731
    mixes = [i for i, r in enumerate(rows) if r["kind"] == "mix"]
    twins = [i for i, r in enumerate(rows) if r["kind"] == "twin"]
    # evidence: mean trigger situations over all sessions per mix player, for players that have the trait
    opps = {t: [rows[i]["opps"].get(t, 0) for i in mixes if rows[i]["strength"].get(t, 0) > 0] for t in T.TRAITS}
    evidence = {t: round(sum(v) / max(1, len(v)), 2) for t, v in opps.items()}
    gated = a.gated or [t for t in T.TRAITS if evidence[t] >= 10]
    res = {"input": a.input, "tables": a.tables, "settings": {"prior0": a.prior0, "temper": a.temper,
           "min_cell_players": a.min_cell_players}, "evidence_per_player": evidence, "gated": gated, "by_sessions": {}}
    v1all = v1_scores(rows)
    for k in a.sessions:
        post, style = score(rows, tables, k, style_model, a)
        mr = [rows[i] for i in mixes]
        P, S, V = [post[i] for i in mixes], [style[i] for i in mixes], [v1all[i] for i in mixes]
        per = {}
        for t in T.TRAITS:
            lb = [lab(r, t) for r in mr]
            per[t] = {"auroc_v2": auroc([p[t] for p in P], lb), "auroc_style": auroc([s[t] for s in S], lb),
                      "auroc_v1": auroc([v[t] for v in V], lb), "present": sum(lb),
                      "twin_false_presence": round(sum(post[i][t] > 0.5 for i in twins) / max(1, len(twins)), 3)}
            per[t] = {kk: (round(vv, 3) if isinstance(vv, float) else vv) for kk, vv in per[t].items()}
        flat = lambda sc: ([sc[j][t] + 1e-6 * T.TRAITS.index(t) for j in range(len(mr)) for t in gated])  # noqa: E731
        lbf = [lab(r, t) for r in mr for t in gated]
        probs = [P[j][t] for j in range(len(mr)) for t in gated]
        out = {"pooled_auroc": {"v2": round(auroc(flat(P), lbf), 3), "style": round(auroc(flat(S), lbf), 3),
                                "v1": round(auroc(flat(V), lbf), 3)},
               "ece": round(ece(probs, lbf), 3),
               "twin_false_presence": round(sum(post[i][t] > 0.5 for i in twins for t in gated) /
                                            max(1, len(twins) * len(gated)), 3),
               "per_trait": per}
        if k == max(a.sessions):
            out["v2_minus_style_ci"] = boot_diff(mr, P, S, lab, gated, reps=a.reps)
            out["v2_minus_v1_ci"] = boot_diff(mr, P, V, lab, gated, reps=a.reps)
            # overlap: partner false presence on held-out-style confusable pairs
            ov = {}
            for x, y in HELDOUT_PAIRS:
                for has, lacks in ((x, y), (y, x)):
                    js = [j for j, r in enumerate(mr) if lab(r, has) and r["strength"].get(lacks, 0) == 0]
                    if js:
                        ov[f"{has}->{lacks}"] = {"players": len(js),
                                                 "false_presence": round(sum(P[j][lacks] > 0.5 for j in js) / len(js), 3)}
            out["overlap"] = ov
        res["by_sessions"][str(k)] = out
        print(k, out["pooled_auroc"], "ece", out["ece"], "twinFP", out["twin_false_presence"], flush=True)
    last = res["by_sessions"][str(max(a.sessions))]
    print("CI v2-style", last["v2_minus_style_ci"], "v2-v1", last["v2_minus_v1_ci"])
    print("per trait", {t: (v["auroc_v2"], v["auroc_style"], v["auroc_v1"]) for t, v in last["per_trait"].items()})
    print("overlap", last["overlap"])
    print("evidence", evidence, "gated", gated)
    json.dump(res, open(a.out, "w"), indent=1)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("collect")
    c.add_argument("--seed", type=int, required=True)
    c.add_argument("--groups", type=int, default=100)
    c.add_argument("--preset", default="deep200")
    c.add_argument("--workers", type=int, default=4)
    c.add_argument("--heldout", action="store_true")
    c.add_argument("--out", required=True)
    f = sp.add_parser("fit")
    f.add_argument("--inputs", nargs="+", required=True)
    f.add_argument("--ridge", type=float, default=1.0)
    f.add_argument("--out", required=True)
    e = sp.add_parser("eval")
    e.add_argument("--input", required=True)
    e.add_argument("--tables", required=True)
    e.add_argument("--sessions", type=int, nargs="+", default=[1, 3, 5])
    e.add_argument("--prior0", type=float, default=2 / 3)
    e.add_argument("--temper", type=float, default=1.0)
    e.add_argument("--min-cell-players", type=int, default=20)
    e.add_argument("--gated", nargs="*")
    e.add_argument("--reps", type=int, default=500)
    e.add_argument("--heldout", action="store_true")
    e.add_argument("--out", required=True)
    a = ap.parse_args()
    {"collect": collect, "fit": fit_cmd, "eval": evaluate}[a.cmd](a)


if __name__ == "__main__":
    main()
