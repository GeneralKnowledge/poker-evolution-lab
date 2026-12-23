"""Self-play laboratory command line.

    python -m selfplay populations
    python -m selfplay run --population mirror --seed 300 --blocks 20 --out runs/p7/mirror_300 [--candidate SPEC]
    python -m selfplay report runs/p7/mirror_300
    python -m selfplay view runs/p7/mirror_300 [--t 3 --rotation 2] [--lead allin_call_weak] [--out file.html]
    python -m selfplay compare --candidate SPEC --seed 301 --blocks 50 --out runs/p7/cmp [--populations ...]
    python -m selfplay diagnose --seed 300 --blocks 10 --out runs/p7/diag     every non-adversarial population
"""
from __future__ import annotations

import argparse
import gzip
import json
import os

from .populations import POPULATIONS, resolve


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m selfplay")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("populations")
    r = sub.add_parser("run")
    r.add_argument("--population", required=True, choices=sorted(POPULATIONS))
    r.add_argument("--seed", type=int, required=True)
    r.add_argument("--blocks", type=int, default=10)
    r.add_argument("--out", required=True)
    r.add_argument("--candidate")
    r.add_argument("--preset", default="standard")
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--verify", type=int, default=1, help="rotations per block replayed without receipts (logging-only check)")
    r.add_argument("--allow-confirm", action="store_true")
    g = sub.add_parser("diagnose")
    g.add_argument("--seed", type=int, required=True)
    g.add_argument("--blocks", type=int, default=10)
    g.add_argument("--out", required=True)
    g.add_argument("--candidate")
    g.add_argument("--populations", nargs="+")
    g.add_argument("--preset", default="standard")
    g.add_argument("--workers", type=int, default=4)
    p = sub.add_parser("report")
    p.add_argument("run_dir")
    v = sub.add_parser("view")
    v.add_argument("run_dir")
    v.add_argument("--t", type=int)
    v.add_argument("--rotation", type=int)
    v.add_argument("--lead")
    v.add_argument("--max", type=int, default=12)
    v.add_argument("--out")
    c = sub.add_parser("compare")
    c.add_argument("--candidate", required=True)
    c.add_argument("--seed", type=int, required=True)
    c.add_argument("--blocks", type=int, default=50)
    c.add_argument("--out", required=True)
    c.add_argument("--populations", nargs="+")
    c.add_argument("--adversarial", action="store_true")
    c.add_argument("--preset", default="standard")
    c.add_argument("--workers", type=int, default=4)
    c.add_argument("--confirm", action="store_true", help="allow confirmation seeds (pre-registered runs only)")
    iv = sub.add_parser("investigate", help="P7 follow-up diagnostics (selfplay/investigate)")
    iv.add_argument("kind", choices=["equity", "openfold", "sizing", "instability", "adaptation"])
    iv.add_argument("run_dir")
    iv.add_argument("--fixed", help="adaptation: the changing_fixed run with the same seed and blocks")
    iv.add_argument("--spec", help="agent under study (default: the current reference)")
    iv.add_argument("--out", help="JSON output (default RUN_DIR/investigate_<kind>.json)")
    iv.add_argument("--rate", type=float, default=0.05, help="instability: share of facing-bet decisions probed")
    iv.add_argument("--max-tournaments", type=int, default=120)
    rc = sub.add_parser("rangecal", help="candidate O1 (read-only): L1.1 ranges vs the fixed-mixture observer")
    rc.add_argument("population")
    rc.add_argument("--seed", type=int, required=True)
    rc.add_argument("--blocks", type=int, default=4)
    rc.add_argument("--out", required=True)
    rc.add_argument("--workers", type=int, default=4)
    rc.add_argument("--confirm", action="store_true", help="allow confirmation seeds (pre-registered runs only)")
    rd = sub.add_parser("rangecal-decide", help="O1 gates over the four gated populations' results")
    rd.add_argument("results", nargs="+", help="POP=path.json")
    rd.add_argument("--out", required=True)
    oe = sub.add_parser("o2eval", help="O2: paired evaluation and pre-registered rules over a compare directory")
    oe.add_argument("compare_dir")
    oe.add_argument("--out", required=True)
    oe.add_argument("--workers", type=int, default=4)
    hi = sub.add_parser("hiit", help="Hidden Information Intelligence Test on a recorded run (slot 0)")
    hi.add_argument("run_dir")
    hi.add_argument("--out", required=True)
    hi.add_argument("--rate", type=float, default=0.3)
    hi.add_argument("--repeats", type=int, default=6)
    hi.add_argument("--workers", type=int, default=4)
    hi.add_argument("--reader", help="extra read-only reader arm, module:function (see hiit.HIITProbe._reader)")
    o3 = sub.add_parser("o3read", help="O3 (read-only): do opponents' bet sizes and lines tell their hands?")
    o3s = o3.add_subparsers(dest="o3cmd", required=True)
    o3f = o3s.add_parser("fit")
    o3f.add_argument("run_dirs", nargs="+")
    o3f.add_argument("--out", required=True)
    o3e = o3s.add_parser("score")
    o3e.add_argument("run_dir")
    o3e.add_argument("--model", required=True)
    o3e.add_argument("--out", required=True)
    o3e.add_argument("--samples", type=int, default=600)
    o3e.add_argument("--confirm", action="store_true", help="allow a confirmation seed (never held-out)")
    o3c = o3s.add_parser("confirm", help="gates over scored confirmation fields (FIELD=rows.jsonl.gz ...)")
    o3c.add_argument("results", nargs="+")
    o3c.add_argument("--model", required=True)
    o3c.add_argument("--out", required=True)
    o3f.add_argument("--confirm", action="store_true", help=argparse.SUPPRESS)
    for x in (o3f, o3e):
        x.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    if a.cmd == "o3read":
        from experience.seeds import purpose_of_seed as classify
        from .investigate import o3read
        if a.o3cmd == "confirm":
            model = json.load(open(a.model))
            rows = {}
            for x in a.results:
                f, path = x.split("=", 1)
                with gzip.open(path, "rt") as fh:
                    rows[f] = [json.loads(ln) for ln in fh]
            res = o3read.confirm_analysis(rows, o3read.fitted_specs(model))
            res["decision"] = o3read.decide(res)
            json.dump(res, open(a.out, "w"), indent=1)
            print(json.dumps(res["decision"], indent=1))
            return
        for d in ([a.run_dir] if a.o3cmd == "score" else a.run_dirs):
            seed = json.load(open(os.path.join(d, "run.json")))["seed"]
            ok = ("dev", "confirm") if (a.o3cmd == "score" and a.confirm) else ("dev",)
            if classify(seed) not in ok:
                raise SystemExit(f"o3read: seed {seed} is {classify(seed)} (allowed here: {ok})")
        if a.o3cmd == "fit":
            m = o3read.fit(a.run_dirs, a.workers)
            json.dump(m, open(a.out, "w"))
            print(json.dumps({"events": m["events"], "cells": {k: len(v) for k, v in m["tables"].items()}}))
        else:
            rows = o3read.score(a.run_dir, json.load(open(a.model)), a.samples, a.workers,
                                a.out.replace(".json", "_rows.jsonl.gz"))
            res = o3read.analyse(rows)
            res["run_dir"], res["model"] = a.run_dir, a.model
            json.dump(res, open(a.out, "w"), indent=1)
            print(json.dumps({k: res["all"][k] for k in ("n", "L1", "TSL")}))
        return
    if a.cmd == "hiit":
        from .investigate import hiit
        rows, cf, same, n, unm = hiit.collect(a.run_dir, rate=a.rate, repeats=a.repeats, workers=a.workers,
                                              reader=a.reader)
        res = hiit.analyse(rows, cf, same, n, unm)
        from poker.reference import CURRENT
        res["fold_prediction"] = hiit.fold_prediction(a.run_dir, CURRENT)
        res["run_dir"] = a.run_dir
        with gzip.open(a.out.replace(".json", "_rows.jsonl.gz"), "wt") as f:
            for x in rows:
                f.write(json.dumps(x) + "\n")
        with gzip.open(a.out.replace(".json", "_cf.jsonl.gz"), "wt") as f:
            for x in cf:
                f.write(json.dumps(x) + "\n")
        json.dump(res, open(a.out, "w"), indent=1, default=str)
        v = res["call_fold_value"]
        print(json.dumps({"n": res["probed_decisions"], "identical": [same, n], "unmapped": unm,
                          "behaviour_value": v["behaviour_value_A_minus_C_all"], "oracle_gap": v["oracle_gap_B_minus_A"]}))
        return
    if a.cmd == "o2eval":
        from .investigate import o2eval
        ev = o2eval.evaluate(a.compare_dir, a.workers)
        ev["decision"] = o2eval.decide(ev)
        json.dump(ev, open(a.out, "w"), indent=1, default=str)
        print(json.dumps(ev["decision"], default=str))
        return
    if a.cmd == "rangecal-decide":
        from .investigate import rangecal
        res = rangecal.decide(dict(x.split("=", 1) for x in a.results))
        json.dump(res, open(a.out, "w"), indent=1, default=str)
        print(json.dumps({"gates": res["gates"], "verdict": res["verdict"]}))
        return
    if a.cmd == "rangecal":
        from .investigate import rangecal
        res = rangecal.run(a.population, a.seed, a.blocks, a.out, workers=a.workers, allow_confirm=a.confirm)
        g = res["all"]
        print(json.dumps({"n": g["n"], "check": res["logging_only_check"], "seconds": res["seconds"],
                          "nll_F_minus_L": g.get("nll_F_minus_L"), "mae": [g.get("maeL"), g.get("maeF")],
                          "allin": {k: res["facing_allin"].get(k) for k in ("n", "biasL", "biasF", "maeL", "maeF")}}))
        return
    if a.cmd == "populations":
        for name, pop in POPULATIONS.items():
            res = resolve(name)
            print(f"{name:18s} {pop['purpose']:11s} {' | '.join(res['lineup'])}\n{'':31s}{pop['what']}")
    elif a.cmd == "run":
        from .record import run
        from .report import write
        run(a.population, a.seed, a.blocks, a.out, a.candidate, a.preset, a.workers, a.verify, a.allow_confirm)
        rep = write(a.out)
        print(f"report: {os.path.join(a.out, 'report.md')}  leads: {len(rep['leads'])}")
    elif a.cmd == "diagnose":
        from .record import run
        from .report import write
        from .viewer import export
        pops = a.populations or [k for k, v in POPULATIONS.items() if v["purpose"] not in ("adversarial", "generalisation")
                                 and not (k == "ref5_cand" and not a.candidate)]  # = mirror without a candidate
        summary = {}
        for name in pops:
            d = os.path.join(a.out, name)
            run(name, a.seed, a.blocks, d, a.candidate, a.preset, a.workers, 1)
            rep = write(d)
            export(d)
            s0 = rep["slots"][0]
            summary[name] = {"slot0": s0["spec"], "payout_return": s0["payout_return"],
                             "ci95": s0["payout_return_ci95"], "bb_per_100": s0["bb_per_100"],
                             "leads_slot0": rep["pathology"]["counts"].get(s0["spec"], {})}
        with open(os.path.join(a.out, "summary.json"), "w") as f:
            json.dump(summary, f, indent=1)
        print(json.dumps(summary, indent=1))
    elif a.cmd == "report":
        from .report import write
        rep = write(a.run_dir)
        print(f"{len(rep['leads'])} leads; {os.path.join(a.run_dir, 'report.md')}")
    elif a.cmd == "view":
        from .viewer import export
        print(export(a.run_dir, a.out, a.t, a.rotation, a.lead, a.max))
    elif a.cmd == "investigate":
        from poker.reference import CURRENT
        spec = a.spec or CURRENT
        if a.kind == "equity":
            from .investigate import equity as m
            res = m.analyse(m.collect(a.run_dir, [spec]))
        elif a.kind == "openfold":
            from .investigate import openfold as m
            res = m.analyse(*m.collect(a.run_dir, [spec]))
        elif a.kind == "sizing":
            from .investigate import sizing as m
            res = m.analyse(*m.collect(a.run_dir, [spec]))
        elif a.kind == "instability":
            from .investigate import instability as m
            from .record import load_records
            n_slots = sum(s == spec for s in next(load_records(a.run_dir))["lineup"])
            rows, n, ok = m.collect(a.run_dir, spec, rate=a.rate, max_tournaments=a.max_tournaments)
            res = m.analyse(rows, n, ok, a.rate, n_slots)
        else:
            from .investigate import adaptation as m
            res = m.analyse(m.collect(a.run_dir, a.fixed, spec))
        res = {"kind": a.kind, "run_dir": a.run_dir, "spec": spec, **res}
        out = a.out or os.path.join(a.run_dir, f"investigate_{a.kind}.json")
        with open(out, "w") as f:
            json.dump(res, f, indent=1, default=str)
        print(out)
    elif a.cmd == "compare":
        from .compare import compare
        compare(a.candidate, a.seed, a.blocks, a.out, a.populations, a.adversarial, a.preset, a.workers,
                a.confirm)


if __name__ == "__main__":
    main()
