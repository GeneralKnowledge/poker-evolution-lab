"""Candidate vs L1.1 on identical tournaments (P7 experiment type B, "full tournament evaluation").

For each population the candidate sits in slot 0 in one arm and the current reference (L1.1) sits there in the
other; every other seat, every deck, every seat rotation and every opponent's random seed are identical, so slot 0
is compared block by block (paired). Results are reported per population, never only pooled.

This is a COMPARISON, not a promotion. A candidate becomes a reference only through a frozen pre-registered gate
on confirmation seeds (research/level1_gate.py) and the user's decision (experiments/REFERENCE_CHANGELOG.md).
Adversarial populations are refused unless asked for, and are then reported in a separate section.
"""
from __future__ import annotations

import json
import os

from poker.evaluation.metrics import mean_ci
from poker.reference import CURRENT, VERSION

from .detect import detect
from .populations import POPULATIONS, evaluation_populations
from .record import load_records, run


def _slot0(blocks, key, scale=1.0):
    return [sum(s[key][0] for s in b) / len(b) / scale for b in blocks]


def _bb100(blocks, key):
    return [100 * sum(s[key][0] for s in b) / max(1, sum(s["hands"][0] for s in b)) for b in blocks]


def compare(candidate: str, seed: int, blocks: int, out_dir: str, populations: list[str] | None = None,
            adversarial: bool = False, preset: str = "standard", workers: int = 4,
            allow_confirm: bool = False) -> dict:
    pops = populations or evaluation_populations()
    for p in pops:
        if POPULATIONS[p]["purpose"] == "adversarial" and not adversarial:
            raise ValueError(f"{p} is adversarial: kept out of the ordinary comparison (use --adversarial)")
    out = {"candidate": candidate, "reference": CURRENT, "reference_version": VERSION.get(CURRENT), "seed": seed,
           "blocks": blocks, "preset": preset, "populations": {}, "adversarial": {},
           "note": "comparison only; no candidate is promoted by this script"}
    for p in pops:
        arms = {}
        for arm, cand in (("candidate", candidate), ("reference", None)):
            d = os.path.join(out_dir, p, arm)
            meta = run(p, seed, blocks, d, candidate=cand, preset=preset, workers=workers, verify=0, progress=False,
                       allow_confirm=allow_confirm)
            det = detect(load_records(d))
            arms[arm] = {"blocks": meta["_blocks"], "leads": det["counts"].get(cand or CURRENT, {}),
                         "decisions": det["decisions"], "buy_in": meta["config"]["buy_in"]}
        a, b = arms["candidate"]["blocks"], arms["reference"]["blocks"]
        row = {}
        for label, fa, fb in (
                ("payout_return", _slot0(a, "payout", arms["candidate"]["buy_in"]), _slot0(b, "payout", arms["reference"]["buy_in"])),
                ("win_rate", _slot0(a, "win"), _slot0(b, "win")),
                ("bb_per_100", _bb100(a, "bb_won"), _bb100(b, "bb_won")),
                ("allin_adj_bb_per_100", _bb100(a, "adj_bb"), _bb100(b, "adj_bb"))):
            m, lo, hi = mean_ci([x - y for x, y in zip(fa, fb)])
            ma, _, _ = mean_ci(fa)
            mb, _, _ = mean_ci(fb)
            row[label] = {"candidate": ma, "reference": mb, "diff": m, "ci95": [lo, hi]}
        row["leads_candidate"] = arms["candidate"]["leads"]
        row["leads_reference"] = arms["reference"]["leads"]
        (out["adversarial"] if POPULATIONS[p]["purpose"] == "adversarial" else out["populations"])[p] = row
        print(f"  {p}: payout diff {row['payout_return']['diff']:+.3f} {row['payout_return']['ci95']}", flush=True)
    with open(os.path.join(out_dir, "compare.json"), "w") as f:
        json.dump(out, f, indent=1)
    with open(os.path.join(out_dir, "compare.md"), "w") as f:
        f.write(markdown(out))
    return out


def markdown(c: dict) -> str:
    L = [f"# `{c['candidate']}` vs `{c['reference']}` ({c['reference_version']}) in self-play populations", "",
         f"Seed {c['seed']}, {c['blocks']} blocks x 6 seat rotations per population and arm, preset `{c['preset']}`. "
         "Slot 0 only differs; deals, seats and opponents' seeds are identical (paired by block).", "",
         f"**{c['note']}.**", "",
         "| population | payout diff | 95% CI | chips bb/100 diff | 95% CI | leads cand / ref |", "|---|---|---|---|---|---|"]
    for section, rows in (("", c["populations"]), ("adversarial: ", c["adversarial"])):
        for p, r in rows.items():
            pr, cb = r["payout_return"], r["bb_per_100"]
            L.append(f"| {section}{p} | {pr['diff']:+.3f} | [{pr['ci95'][0]:+.3f}, {pr['ci95'][1]:+.3f}] | "
                     f"{cb['diff']:+.1f} | [{cb['ci95'][0]:+.1f}, {cb['ci95'][1]:+.1f}] | "
                     f"{sum(r['leads_candidate'].values())} / {sum(r['leads_reference'].values())} |")
    return "\n".join(L) + "\n"
