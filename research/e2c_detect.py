"""E2-C detection experiment (experiments/e2c_prereg.md): unknown types and behavioural change.

Same session design as E2-B (observer cold:0, 300-hand cash sessions, five opponents, seats rotating),
but every opponent's cumulative counts are kept after *every* hand together with its ground-truth label,
so both mechanisms can be replayed offline exactly as the online agent runs them (same Tracker and
TypeModel code from poker/agents/e2c.py).

  --phase dev      collect on monitor seeds, grid-search pi_other / window / h, write the frozen
                   type model (results/e2c_typemodel.json) by the rules in the prereg
  --phase confirm  collect on confirmation seeds with the CONFIRM opponents, evaluate with the frozen file
Reference = E2-B's classifier with no 'other' hypothesis and no tracker (cumulative counts).
"""
from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
from collections import defaultdict
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, ".")
from poker.agents.e2c import STATS, Tracker, TypeModel, raw_counts  # noqa: E402
from poker.agents.e2c_opponents import SCENARIOS, UNSEEN_CONFIRM, UNSEEN_DEV  # noqa: E402
from poker.environment.game import play_hand  # noqa: E402
from research.e2b_identify import FAMILY, TYPES  # noqa: E402
from tournaments.opponents import make  # noqa: E402
from tournaments.runner import deck_for  # noqa: E402

HANDS = 300
CHECK = [20, 50, 100, 200, 300]
DEV_SCEN = ["st2man", "man2st", "alt", "drift", "noisy", "burst"]
CONF_SCEN = ["c_st2man", "c_man2st", "c_alt", "c_drift", "c_noisy", "c_burst"]


def session(args):
    seed, idx, pool, group = args
    from poker.strategy.equity import preflop_percentile_table
    preflop_percentile_table()
    off = {"known": 0, "unseen": 1, "scen": 2}[group]
    rng = random.Random(seed * 1_000_003 + idx + 7_777 * off)
    opp = [rng.choice(pool) for _ in range(5)]
    lineup = ["cold:0"] + opp
    agents = [make(s, seed * 7919 + idx * 31 + i) for i, s in enumerate(lineup)]
    names = [f"P{i + 1}" for i in range(6)]
    obs = agents[0]
    seqs = [np.zeros((HANDS, 2 * len(STATS)), dtype=np.int16) for _ in range(5)]
    labels = [[] for _ in range(5)]
    for h in range(HANDS):
        deck = deck_for(seed, idx * HANDS + h + 300_000 * off)
        r = h % 6
        order = [(i + r) % 6 for i in range(6)]
        play_hand([agents[i] for i in order], deck, players=[names[i] for i in order])
        for i in range(1, 6):
            seqs[i - 1][h] = raw_counts(obs.model, names[i])
            labels[i - 1].append(getattr(agents[i], "label", opp[i - 1]))
    return [{"seed": seed, "table": idx, "group": group, "spec": opp[i], "seq": seqs[i], "labels": labels[i]}
            for i in range(5)]


def collect(seeds, tables, pool, group, workers=4):
    jobs = [(s, i, pool, group) for s in seeds for i in range(tables)]
    out = []
    with Pool(workers) as p:
        for rows in p.imap_unordered(session, jobs):
            out += rows
    return out


# ---------------- type model ----------------
def reference_model(path="results/e2b_confirm.json"):
    d = json.load(open(path))
    return d["model"], d["tau"]


def other_from_types(types):
    """Broad 'other' hypothesis: per statistic, the Beta matching the mean and total variance of the
    15-type mixture (between-type spread + within-type spread), with concentration capped low."""
    other = {}
    for s in STATS:
        ms, vs = [], []
        for par in types.values():
            a, b = par[s]
            m = a / (a + b)
            ms.append(m)
            vs.append(m * (1 - m) / (a + b + 1))
        m = sum(ms) / len(ms)
        v = sum(vs) / len(vs) + sum((x - m) ** 2 for x in ms) / len(ms)
        k = min(max(m * (1 - m) / v - 1, 1.0), 4.0)
        other[s] = (m * k, (1 - m) * k)
    return other


# ---------------- evaluation ----------------
def fam(t):
    return FAMILY.get(t, t)


def open_set_metrics(tm, rows, use_other=True, tracker_cfg=None):
    """Per checkpoint on stationary rows (known types and unseen types). Counts = cumulative, or the
    tracker's current view when tracker_cfg is given."""
    out = {}
    views = {}
    if tracker_cfg:
        for k, r in enumerate(rows):
            tr = Tracker(**tracker_cfg)
            views[k] = {}
            for h in range(HANDS):
                tr.update(r["seq"][h].tolist())
                if h + 1 in CHECK:
                    views[k][h + 1] = tr.current()
    for n in CHECK:
        st = defaultdict(float)
        bins = defaultdict(lambda: [0, 0.0, 0.0])
        for k, r in enumerate(rows):
            c = views[k][n] if tracker_cfg else r["seq"][n - 1].tolist()
            p = tm.posterior(c, open_set=use_other)
            truth = r["labels"][n - 1]
            unseen = truth == "other"
            po = p.get("other", 0.0)
            flag = po > 0.5
            known_top = max((t for t in p if t != "other"), key=p.get)
            top = "other" if flag else known_top
            ok = top == truth
            g = "u" if unseen else "k"
            st[g + "_n"] += 1
            st[g + "_flag"] += flag
            st[g + "_maxknown"] += p[known_top]
            st[g + "_sure90"] += p[known_top] > 0.9
            if not flag:
                st["cover"] += 1
                st["cover_ok"] += ok
            else:
                st["abst"] += 1
                st["abst_ref_wrong"] += r["_ref_top"][n] != truth if "_ref_top" in r else 0
            st["nll"] += -math.log(max(p.get(truth, 0.0), 1e-12))
            pt = max(p.values())
            b = min(int(pt * 10), 9)
            bins[b][0] += 1
            bins[b][1] += pt
            bins[b][2] += (max(p, key=p.get) == truth)
            st["N"] += 1
        N = st["N"]
        un, kn = max(st["u_n"], 1), max(st["k_n"], 1)
        tp, fp = st["u_flag"], st["k_flag"]
        out[n] = {
            "n_known": int(st["k_n"]), "n_unseen": int(st["u_n"]),
            "false_unknown_rate_known": fp / kn, "unknown_recall": tp / un,
            "unknown_precision": tp / (tp + fp) if tp + fp else None,
            "mean_max_known_posterior_unseen": st["u_maxknown"] / un,
            "share_unseen_known_post_over_0.9": st["u_sure90"] / un,
            "coverage": st["cover"] / N, "selective_accuracy": st["cover_ok"] / max(st["cover"], 1),
            "abstained": int(st["abst"]),
            "abstain_where_reference_wrong": st["abst_ref_wrong"] / max(st["abst"], 1),
            "ece": sum(abs(v[1] - v[2]) for v in bins.values()) / N, "nll": st["nll"] / N,
        }
    return out


def ref_tops(ref, rows):
    for r in rows:
        r["_ref_top"] = {}
        for n in CHECK:
            p = ref.posterior(r["seq"][n - 1].tolist(), open_set=False)
            r["_ref_top"][n] = max(p, key=p.get)


def change_points(labels):
    out = []
    for h in range(1, len(labels)):
        if labels[h] != labels[h - 1] and labels[h - 1] != "drift":
            out.append(h)  # hand index (0-based) of the first hand under the new regime
    return out


def run_tracker(seq, cfg):
    tr = Tracker(**cfg)
    views = []
    for h in range(HANDS):
        tr.update(seq[h].tolist())
        views.append(tr.reset_at)
    return tr, views


def change_metrics(tm, rows, cfg, kinds, by_spec=False):
    """Per scenario kind (or per opponent spec with by_spec): false alarms /100 hands outside change periods, first-change delay, recovery."""
    by = defaultdict(lambda: defaultdict(list))
    for r in rows:
        kind = kinds.get(r["spec"], "stationary")
        tr, resets = run_tracker(r["seq"], cfg)
        cps = change_points(r["labels"])
        alarms = [a for a in tr.alarms]  # hands observed when fired (1-based count)
        b = by[r["spec"] if by_spec else kind]
        if kind in ("stationary", "noisy", "deceptive"):
            b["false_alarms"].append(len(alarms))
            b["hands"].append(HANDS)
            continue
        c = cps[0] if cps else None
        if c is None:
            continue
        pre = [a for a in alarms if a <= c]
        b["false_alarms"].append(len(pre))
        b["hands"].append(c)
        post = [a - c for a in alarms if a > c]
        nxt = cps[1] if len(cps) > 1 else HANDS
        b["detected"].append(bool(post) and post[0] <= nxt - c)
        b["delay"].append(post[0] if post and post[0] <= nxt - c else None)
        # recovery: first hand >= c from which the classifier's top type on the current view equals the
        # post-change label (checked every 10 hands, at most until the next change); reference = cumulative
        target = r["labels"][min(nxt, HANDS) - 1] if kind != "drift" else r["labels"][-1]
        if target in ("drift", "other"):
            continue
        for name, use_tr in (("recovery", True), ("recovery_reference", False)):
            rec = None
            tr2 = Tracker(**cfg)
            for h in range(min(nxt, HANDS)):
                tr2.update(r["seq"][h].tolist())
                if h >= c and (h - c) % 10 == 9:
                    cc = tr2.current() if use_tr else r["seq"][h].tolist()
                    p = tm.posterior(cc, open_set=False)
                    if max(p, key=p.get) == target:
                        rec = h + 1 - c
                        break
            b[name].append(rec)
        for lag in (0, 50, 100):
            h = c + lag - 1
            if h < min(nxt, HANDS) and h >= 0:
                lab = r["labels"][c - 1] if lag == 0 else target
                tr3 = Tracker(**cfg)
                for k in range(h + 1):
                    tr3.update(r["seq"][k].tolist())
                for name, cc in (("acc_tracker", tr3.current()), ("acc_reference", r["seq"][h].tolist())):
                    p = tm.posterior(cc, open_set=False)
                    b[f"{name}_{lag}"].append(max(p, key=p.get) == lab)
    out = {}
    for kind, b in by.items():
        o = {"opponents": len(b["hands"]),
             "false_alarms_per_100": 100 * sum(b["false_alarms"]) / max(sum(b["hands"]), 1)}
        if b["detected"]:
            d = [x for x in b["delay"] if x is not None]
            o["detected_share"] = sum(b["detected"]) / len(b["detected"])
            o["detected_within_50"] = sum(1 for x in b["delay"] if x is not None and x <= 50) / len(b["delay"])
            o["detected_within_100"] = sum(1 for x in b["delay"] if x is not None and x <= 100) / len(b["delay"])
            o["median_delay"] = statistics.median(d) if d else None
            for name in ("recovery", "recovery_reference"):
                v = b[name]
                if v:
                    got = [x for x in v if x is not None]
                    o[f"{name}_share"] = len(got) / len(v)
                    o[f"{name}_median"] = statistics.median(got) if got else None
            for k in list(b):
                if k.startswith("acc_"):
                    o[k] = sum(b[k]) / len(b[k])
        out[kind] = o
    return out


def kinds_of(names):
    return {f"e2c:{s}": SCENARIOS[s][2] for s in names}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["dev", "confirm"], required=True)
    ap.add_argument("--seeds", type=int, nargs="+", required=True)
    ap.add_argument("--known-tables", type=int, default=60)
    ap.add_argument("--unseen-tables", type=int, default=40)
    ap.add_argument("--scen-tables", type=int, default=50)
    ap.add_argument("--model", default="results/e2c_typemodel.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--cache", default=None, help="pickle of collected rows (re-analysis without re-play)")
    a = ap.parse_args()
    from experience.seeds import purpose_of_seed
    want = "monitor" if a.phase == "dev" else "confirm"
    assert all(purpose_of_seed(s) == want for s in a.seeds), f"{a.phase} needs {want} seeds"
    unseen = UNSEEN_DEV if a.phase == "dev" else UNSEEN_CONFIRM
    scen = DEV_SCEN if a.phase == "dev" else CONF_SCEN
    import os
    import pickle
    if a.cache and os.path.exists(a.cache):
        known, unk, sc = pickle.load(open(a.cache, "rb"))
    else:
        known = collect(a.seeds, a.known_tables, TYPES, "known")
        unk = collect(a.seeds, a.unseen_tables, [f"e2c:{u}" for u in unseen], "unseen")
        sc = collect(a.seeds, a.scen_tables, [f"e2c:{s}" for s in scen], "scen")
        if a.cache:
            pickle.dump((known, unk, sc), open(a.cache, "wb"))
    print("rows", len(known), len(unk), len(sc), flush=True)
    types, tau = reference_model()
    ref = TypeModel(types, tau)
    stationary = known + unk
    ref_tops(ref, stationary)
    kinds = kinds_of(scen)
    res = {"phase": a.phase, "seeds": a.seeds, "reference": {"open_set": open_set_metrics(ref, stationary, False)}}
    if a.phase == "dev":
        other = other_from_types(types)
        grid_pi = {}
        for pi in [0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.3]:
            tm = TypeModel(types, tau, other, pi)
            grid_pi[pi] = open_set_metrics(tm, stationary, True)
            m = grid_pi[pi]
            print("pi", pi, " ".join(f"n{n}: fu {m[n]['false_unknown_rate_known']:.3f} rec {m[n]['unknown_recall']:.2f}"
                                     for n in CHECK), flush=True)
        # rule: largest pi with false-unknown rate on known types <= 0.05 at every checkpoint
        ok = [pi for pi, m in grid_pi.items() if all(m[n]["false_unknown_rate_known"] <= 0.05 for n in CHECK)]
        pi = max(ok) if ok else min(grid_pi)
        tm = TypeModel(types, tau, other, pi)
        grid_tr = {}
        for W in (30, 40, 60):
            for h in (2.0, 2.5, 3.0, 3.5, 4.0, 5.0):
                cfg = {"window": W, "h": h, "min_long": 30}
                cm = change_metrics(tm, known + sc, cfg, kinds)
                grid_tr[f"{W},{h}"] = cm
                print("W", W, "h", h, " ".join(f"{k}: fa {v['false_alarms_per_100']:.2f}"
                                               + (f" d {v.get('median_delay')} w100 {v.get('detected_within_100', 0):.2f}"
                                                  if "median_delay" in v else "") for k, v in cm.items()), flush=True)
        # rule: among configs with false alarms <= 0.10 per 100 hands on stationary known types, the one
        # with the highest mean abrupt detected-within-100 share; ties -> smaller median delay
        def score(cm):
            ab = cm.get("abrupt", {})
            return (ab.get("detected_within_100", 0), -(ab.get("median_delay") or 999))
        okc = {k: v for k, v in grid_tr.items() if v["stationary"]["false_alarms_per_100"] <= 0.10}
        best = max(okc, key=lambda k: score(okc[k])) if okc else min(
            grid_tr, key=lambda k: grid_tr[k]["stationary"]["false_alarms_per_100"])
        W, h = best.split(",")
        cfg = {"window": int(W), "h": float(h), "min_long": 30}
        tm.dump(a.model, tracker=cfg, source="E2-B results/e2b_confirm.json types+tau; other = mixture-matched "
                "Beta (k<=4); pi_other and tracker chosen on dev monitor seeds " + str(a.seeds))
        res.update({"grid_pi_other": grid_pi, "grid_tracker": grid_tr, "chosen": {"pi_other": pi, "tracker": cfg}})
    else:
        d = json.load(open(a.model))
        tm = TypeModel(d["types"], d["tau"], d["other"], d["pi_other"])
        cfg = d["tracker"]
    res["e2c"] = {"open_set": open_set_metrics(tm, stationary, True),
                  "open_set_tracker_view": open_set_metrics(tm, stationary, True, cfg),
                  "change": change_metrics(tm, known + sc, cfg, kinds)}
    res["reference"]["change_no_tracker"] = "reference never signals unknown or change (no mechanism)"
    res["by_unseen_type"] = {u: open_set_metrics(tm, [r for r in unk if r["spec"] == f"e2c:{u}"], True)[100]
                             for u in unseen}
    res["by_scenario"] = change_metrics(tm, sc, cfg, kinds, by_spec=True)
    json.dump(res, open(a.out, "w"), indent=1, default=float)
    for k in ("open_set", "open_set_tracker_view"):
        print(k)
        for n, m in res["e2c"][k].items():
            print(f"  n={n}: false-unknown {m['false_unknown_rate_known']:.3f} recall {m['unknown_recall']:.2f} "
                  f"prec {m['unknown_precision']} sel-acc {m['selective_accuracy']:.2f} cover {m['coverage']:.2f} "
                  f"ECE {m['ece']:.3f} nll {m['nll']:.2f}", flush=True)
    print("reference open set")
    for n, m in res["reference"]["open_set"].items():
        print(f"  n={n}: sure>0.9 unseen {m['share_unseen_known_post_over_0.9']:.2f} ECE {m['ece']:.3f} nll {m['nll']:.2f}")
    print(json.dumps(res["e2c"]["change"], indent=1, default=float))
    print(json.dumps(res["by_scenario"], indent=1, default=float))


if __name__ == "__main__":
    main()
