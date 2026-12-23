"""Level 1 gate: the frozen Level 1 contract (21 December 2026) applied whole, in one runner (milestone M1).

Two modes, both on the nine frozen fields (research/level1_fields.py), slot 0 = the agent under test, paired
with a comparator arm on the same seed, deals and rotations:

  agent      M1 for an agent (user decision 19:27, finding G4). Comparator = E1-A (`mathematical`).
             Pass = payout return lower bound above 1.0 on every field; pooled payout and pooled chip EV
             above E1-A (lower bound > 0); every field non-inferior (lower bound > -0.05 buy-ins); probes P1-P3
             pass their absolute thresholds on upper bounds; slices vs E1-A no loss beyond 10 bb/100 (lower
             bound) where the slice is powered (expected half-width <= 10 bb/100), others diagnostic.
  candidate  A strategic candidate vs the current Level 1 reference (poker/reference.py; L1.0 `e1b_hu`, L1.1 `e1b_hu_sc`). Pass = non-inferior on the
             contract margins (pooled payout 0.02 buy-ins, pooled chip EV 1 bb/SNG, every field 0.05, powered
             slices 10 bb/100) and probes non-inferior (leak_probes --ref-hist, 0.02); an improvement claim also
             needs the pooled lower bound above 0. The adversarial gate is run separately.

Pooled = 0.5 x mean(soft, competent, deceptive) + 0.5 x mean(six Weak Player League tables), pooled inside each
tournament block first (every field shares block t's cards), interval over blocks. Stage results (players
left) are reported per arm as ICM equity at stage entry and chips per stage (descriptive; payout is not additive).
Cash and heads-up results never enter this gate.

    PYTHONPATH=. python research/level1_gate.py --mode agent --cand e1b_hu --seed 45 --blocks 100 \
        --hist /home/user/dis/l1gate --out results/level1_gate_ref_45.json
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

sys.path.insert(0, ".")
from poker.evaluation.metrics import mean_ci  # noqa: E402
from research.level1_fields import FIELDS  # noqa: E402
from research.slice_margins import compare  # noqa: E402
from poker.reference import CURRENT, VERSION, ProvenanceError, check_reuse, provenance  # noqa: E402
from sng.runner import blocks_from_histories, run_sng  # noqa: E402

GROUPS = {"original": ["soft", "competent", "deceptive"],
          "league": ["weak_station", "weak_passive", "weak_lag", "weak_fitfold", "weak_beginner", "weak_mixed"]}
MARGIN = {"pooled_payout": 0.02, "pooled_chips_bb": 1.0, "field_payout": 0.05, "slice_bb100": 10.0}
COMPARATOR = {"agent": "mathematical", "candidate": CURRENT}  # candidate mode: the current Level 1 reference


def hist_path(d, seed, field, name):
    return os.path.join(d, f"{seed}_{field}_{name}.jsonl.gz")


def ensure(spec, name, field, a):
    """Play the field unless a finished history exists; a reused history must carry provenance matching the code
    now running (same spec, same game code, same reference source), the same blocks and preset, else refusal."""
    p = hist_path(a.hist, a.seed, field, name)
    side = p + ".prov.json"
    want = {"blocks": a.blocks, "preset": a.preset, "field": field, "lineup": [spec] + FIELDS[field]}
    if os.path.exists(p):
        rec = json.load(open(side)) if os.path.exists(side) else None
        check_reuse(rec, spec)
        for k, v in want.items():
            if rec.get(k) != v:
                raise ProvenanceError(f"{p}: stored {k} {rec.get(k)!r} != {v!r}")
        return p
    run_sng([spec] + FIELDS[field], a.seed, a.blocks, cfg=a.preset, workers=a.workers, histories=p + ".part",
            allow_confirm=a.confirm)
    json.dump({**provenance(spec), **want}, open(side + ".part", "w"), indent=1)
    os.replace(side + ".part", side)
    os.replace(p + ".part", p)
    return p


def per_block(path):
    """t -> slot-0 payout return, all-in-adjusted chip EV (bb per tournament), stage equity/bb (mean over rotations)."""
    out = {}
    for t, b in enumerate(blocks_from_histories(path)):
        n = len(b)
        buy_in = 1.0
        st = {}
        for k in b[0]["stage_icm"][0]:
            st[k] = {"equity": sum(s["stage_icm"][0][k] for s in b) / n, "bb": sum(s["stage_bb"][0][k] for s in b) / n}
        out[b[0]["t"]] = {"payout": sum(s["payout"][0] for s in b) / n / buy_in,
                          "chips": sum(s["adj_bb"][0] for s in b) / n, "stage": st}
    return out


def ci(vals):
    m, lo, hi = mean_ci(vals)
    return {"mean": round(m, 4), "ci95": [round(lo, 4), round(hi, 4)]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["agent", "candidate"], required=True)
    ap.add_argument("--cand", required=True, help="agent spec in slot 0")
    ap.add_argument("--comparator", help="default: mathematical (agent mode) / the current Level 1 reference (candidate mode)")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=600, help="tournament blocks per field (contract: 600 to confirm)")
    ap.add_argument("--hist", required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--confirm", action="store_true", help="fresh confirm seed (9906+), frozen rule only")
    ap.add_argument("--mix-spec", default="experiments/gate/mix_spec_e1b_hu.json")
    ap.add_argument("--preset", default="standard", help="SNG structure; the Level 1 contract is 'standard'")
    ap.add_argument("--fieldset", default="l1", choices=["l1", "m5", "m5_heldout", "lunatic"],
                    help="l1 = the 9 Level 1 fields (contract); m5 / lunatic = diagnostic fieldsets (research/m5_fields.py)")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    global FIELDS
    if a.fieldset != "l1":
        from research.m5_fields import FIELDS_LUNATIC, FIELDS_M5, FIELDS_M5_HELDOUT
        FIELDS = {"m5": FIELDS_M5, "m5_heldout": FIELDS_M5_HELDOUT, "lunatic": FIELDS_LUNATIC}[a.fieldset]
    if a.confirm:
        assert 9906 <= a.seed <= 9999, "confirm seeds 9906-9999 (9900-9905 used)"
    comp = a.comparator or COMPARATOR[a.mode]
    if a.confirm and provenance(comp)["dirty"]:
        raise ProvenanceError("confirmation runs need a clean checkout (uncommitted changes would not be in the SHA)")
    os.makedirs(a.hist, exist_ok=True)
    C, R = a.cand.replace(":", "_").replace(",", "_"), comp.replace(":", "_").replace(",", "_")  # history names
    rep = {"mode": a.mode, "preset": a.preset, "fieldset": a.fieldset, "cand": a.cand, "comparator": comp, "comparator_reference_version": VERSION.get(comp), "provenance": {"comparator": provenance(comp), "candidate": provenance(a.cand)}, "seed": a.seed, "blocks": a.blocks,
           "margins": MARGIN, "fields": {}, "contract": "Level 1 contract, frozen 21 Dec 13:28; M1 definition 19:27"}
    pooled = {"payout": {}, "chips": {}}
    for field in FIELDS:
        pc, pr = ensure(a.cand, C, field, a), ensure(comp, R, field, a)
        bc, br = per_block(pc), per_block(pr)
        ts = sorted(set(bc) & set(br))
        g = "original" if field in GROUPS["original"] else "league"
        w = 0.5 / len(GROUPS[g])
        for key in ("payout", "chips"):
            for t in ts:
                pooled[key][t] = pooled[key].get(t, 0.0) + w * (bc[t][key] - br[t][key])
        sl = compare(a.hist, a.seed, field, R, C, a.blocks)
        slices = {}
        for k, v in sl["slices"].items():
            h = v["hands_per_sng"]
            if not h:
                continue
            lo, hi = (100 * x / h for x in v["ci95"])
            powered = v["half_at_confirm_bb100"] is not None and v["half_at_confirm_bb100"] <= MARGIN["slice_bb100"]
            slices[k] = {"diff_bb100": round(100 * v["diff_bb_per_sng"] / h, 2), "ci95": [round(lo, 2), round(hi, 2)],
                         "powered": powered, "pass": (lo > -MARGIN["slice_bb100"]) if powered else None}
        fd = ci([bc[t]["payout"] - br[t]["payout"] for t in ts])
        stages = {}
        for k in bc[ts[0]]["stage"]:
            stages[k] = {arm: {"equity_at_entry": ci([b[t]["stage"][k]["equity"] for t in ts])["mean"],
                               "bb_per_sng": ci([b[t]["stage"][k]["bb"] for t in ts])["mean"]}
                         for arm, b in (("cand", bc), ("comp", br))}
        rep["fields"][field] = {
            "cand_payout_return": ci([bc[t]["payout"] for t in ts]),
            "payout_diff": fd,
            "chips_diff_bb": ci([bc[t]["chips"] - br[t]["chips"] for t in ts]),
            "non_inferior": fd["ci95"][0] > -MARGIN["field_payout"],
            "slices": slices,
            "stages": stages,
        }
        print(f"{field:14s} cand {rep['fields'][field]['cand_payout_return']['mean']:.3f}  "
              f"diff {fd['mean']:+.3f} [{fd['ci95'][0]:+.3f},{fd['ci95'][1]:+.3f}]", flush=True)
    rep["pooled"] = {k: ci([v[t] for t in sorted(v)]) for k, v in pooled.items()}
    # probes on the candidate's histories (decided on bounds; candidate mode adds the paired comparison)
    probe_out = a.out.replace(".json", "_probes.json")
    cmd = [sys.executable, "research/leak_probes.py", *[hist_path(a.hist, a.seed, f, C) for f in FIELDS],
           "--mix-spec", a.mix_spec, "--out", probe_out]
    if a.mode == "candidate":
        cmd += ["--ref-hist", *[hist_path(a.hist, a.seed, f, R) for f in FIELDS]]
    subprocess.run(cmd, check=True, env={**os.environ, "PYTHONPATH": "."})
    pr = json.load(open(probe_out))
    probes = {k: pr["pooled"][k]["pass"] for k in ("P1", "P2", "P3")}
    probes["P4"] = "not measurable"
    rep["probes"] = probes
    F = rep["fields"]
    slice_fail = sorted(f"{f}/{k}" for f in F for k, v in F[f]["slices"].items() if v["pass"] is False)
    if a.mode == "agent":
        checks = {
            "payout_above_break_even_every_field": all(v["cand_payout_return"]["ci95"][0] > 1.0 for v in F.values()),
            "pooled_payout_above_comparator": rep["pooled"]["payout"]["ci95"][0] > 0,
            "pooled_chips_above_comparator": rep["pooled"]["chips"]["ci95"][0] > 0,
            "every_field_non_inferior": all(v["non_inferior"] for v in F.values()),
            "probes_P1_P3_pass": all(probes[k] for k in ("P1", "P2", "P3")),
            "powered_slices_non_inferior": not slice_fail,
        }
    else:
        vs = pr.get("vs_reference", {})
        checks = {
            "pooled_payout_non_inferior": rep["pooled"]["payout"]["ci95"][0] > -MARGIN["pooled_payout"],
            "pooled_chips_non_inferior": rep["pooled"]["chips"]["ci95"][0] > -MARGIN["pooled_chips_bb"],
            "every_field_non_inferior": all(v["non_inferior"] for v in F.values()),
            "powered_slices_non_inferior": not slice_fail,
            "probes_non_inferior": bool(vs.get("P1_pass")) and bool(vs.get("P3_pass")),
        }
        rep["improvement_claim"] = rep["pooled"]["payout"]["ci95"][0] > 0
    rep["checks"], rep["slice_failures"] = checks, slice_fail
    rep["pass"] = all(checks.values())
    print(json.dumps({"pooled": rep["pooled"], "probes": probes, "checks": checks, "pass": rep["pass"]}, indent=1))
    json.dump(rep, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
