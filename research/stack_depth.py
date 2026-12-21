"""Controlled stack-depth experiment (user 2026-12-21 12:51Z): does the edge over weak players survive every depth?

Same Weak Player League tables (five single-profile tables + the mixed table), every stack fixed at D big blinds,
everything else paired (same seed, decks, seats):
  cash  every hand starts from D bb each (no carry-over): chip EV per depth, bb/100 all-in adjusted, paired vs E1-A
  sng   six-entrant SNG started at D bb (standard blind schedule from level 1): payout return and chip EV per SNG,
        paired vs E1-A
Arms: E1-A (control), HU-fix, E1-B+HU, E1-C. EXPLORATORY unless run on confirmation seeds under a prereg.
"""
import argparse
import json
import sys

sys.path.insert(0, ".")
from research.e1c_sng import paired as sng_paired  # noqa: E402
from sng.config import SNGConfig  # noqa: E402
from sng.runner import run_sng  # noqa: E402
from tournaments.runner import TableConfig, paired_diff, run_match  # noqa: E402

ARMS = {"E1-A": "mathematical", "HU-fix": "e1a_hu", "E1-B+HU": "e1b_hu", "E1-C": "e1c"}
FIELDS = {**{f"weak_{k}": [f"weak:{k}"] * 5 for k in ("station", "passive", "lag", "fitfold", "beginner")},
          "weak_mixed": ["weak:station", "weak:passive", "weak:lag", "weak:fitfold", "weak:beginner"]}
DEPTHS = [6, 15, 30, 60]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--decks", type=int, default=600)
    ap.add_argument("--blocks", type=int, default=100)
    ap.add_argument("--parts", nargs="+", default=["cash", "sng"])
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = {"seed": a.seed, "depths": DEPTHS, "cash": {}, "sng": {}}
    for part in a.parts:
        for d in DEPTHS:
            for f, field in FIELDS.items():
                runs = {}
                for arm, spec in ARMS.items():
                    if part == "cash":
                        runs[arm] = run_match([spec] + field, a.decks, a.seed, cfg=TableConfig(stack_bb=d))
                    else:
                        cfg = SNGConfig(name=f"start{d}bb", stack=d * 20)
                        runs[arm] = run_sng([spec] + field, a.seed, a.blocks, cfg, workers=4)
                cell = {}
                for arm in ARMS:
                    if arm == "E1-A":
                        continue
                    if part == "cash":
                        cell[arm] = paired_diff(runs[arm], runs["E1-A"])
                    else:
                        p = sng_paired(runs[arm], runs["E1-A"])
                        cell[arm] = {"payout": p["payout_return"], "chip_ev_bb_per_sng": p["chip_ev_bb_per_sng"]}
                if part == "cash":
                    cell["E1-A_bb100_abs"] = runs["E1-A"]["agents"][0]["allin_adj_bb_per_100"]
                else:
                    cell["E1-A_payout_abs"] = runs["E1-A"]["agents"][0]["payout_return"]
                out[part].setdefault(str(d), {})[f] = cell
                line = "  ".join(
                    f"{arm} {(v['diff_bb_per_100'] if part == 'cash' else v['payout']['diff']):+.3f}"
                    for arm, v in cell.items() if isinstance(v, dict))
                print(part, d, f, line, flush=True)
                json.dump(out, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
