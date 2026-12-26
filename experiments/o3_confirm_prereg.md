# O3-read confirmation on seed 9941: does the size reader generalise to unfamiliar opponents? (pre-registered)

Requested by the user on 23 Dec 09:11. Read-only: L1.1's decisions, ranges and opponent adaptation are unchanged, and
nothing from this run enters a decision. L1.1 stays frozen throughout. Dev result: `experiments/o3_size_line_reader.md`.

## Frozen reader

- Model: `results/p7/o3/model_305_306.json`, sha256 `c21bdc306de4d4d2f0aa3655c53f2f8f4f60240dec048e8dec7dc74c762f0f7b`
  (fitted on dev seeds 305–306). No parameter is changed after seed 9941 is seen.
- Reader code: `selfplay/investigate/o3read.py` `Reader` and `events`, unchanged since c7bf0c3. This commit adds only
  per-opponent score records, the confirmation analysis and the generalisation fields.
- **Primary reader: TS** (preflop action + action type + bet/raise size and call price). The dev run showed that line
  (TSL) adds nothing, so TS is the reader under test; TSL is still scored and reported. This choice is made before
  seed 9941 is run.

## Fields (seed 9941, confirmation, 40 blocks × 6 rotations each)

Seven fields whose opponents the reader was never fitted on (fit opponents are listed in `o3read.FIT_SPECS`):

| Field | Opponents |
|---|---|
| gen_soft | random, station, tight, aggressive, balanced (Level 1 "soft") |
| gen_deceptive | profile:value, profile:bluffer, profile:switch, baitswitch, showbluffer (Level 1 "deceptive") |
| gen_weak_mixed | the five Weak League players |
| gen_adv_deceivers | adv:sizer ×2, adv:randomiser, adv:adapter, adv:feeder (M5: size and line deceivers) |
| gen_heldout_a | baitswitch, showbluffer, adv:tilt*, weak:lag, profile:switch (M5 held-out field) |
| gen_heldout_b | profile:value, adv:drifter*, weak:station, baitswitch, adv:mistake (M5 held-out field) |
| mirror | five copies of L1.1 itself (never in the fit data) |

\* adv:tilt and adv:drifter were in the fit data; they are tagged familiar in the per-personality table. Seed 9941 is
a confirmation seed (reserved for this thread, unused); held-out seeds 500–999 are not touched.

## Metrics (unchanged from dev)

At L1.1's call/fold decisions facing a post-flop bet, for every opponent still in: range log loss (nats) and 80%
coverage of the actual holding; our equity against the ranges vs the true equity against the actual holdings (bias,
MAE); all-in equity bias (rows facing an all-in); comparison with any two cards (prior) and with L1.1's own ranges.
95% cluster bootstrap CIs over (field, tournament, rotation), 1,000 resamples.

## Gates

- G1 size information, pooled: TS − T log loss, CI upper bound < 0.
- G2 across fields: TS − T log loss point estimate < 0 in at least 5 of 7 fields, and no field significantly worse
  (CI lower bound > 0).
- G3 equity vs L1.1: TS − L1.1 equity MAE, pooled CI upper bound < 0, and no field significantly worse.
- G4 vs any two cards: TS − prior log loss, pooled CI upper bound < 0, and no field significantly worse.
- G5 all-in optimism: |bias TS| − |bias L1.1| on all-in rows, pooled CI upper bound < 0.
- Per personality (each opponent program; at least 150 opponent-instances for ranges, 100 heads-up rows for equity).
  A serious regression is any of: size makes its range significantly worse (TS − T CI lower > 0); TS significantly
  worse than any two cards; heads-up equity MAE worse than L1.1's by more than 0.01 (CI lower > 0.01).
  Programs with too few rows are listed as too few to judge, not as passing.

## Decision (the user's table)

| Outcome | Rule | Decision |
|---|---|---|
| Generalises across unfamiliar fields | G1–G5 pass and no serious personality regression | proceed to candidate design (behind the price guard, then evolved exploiters) |
| Pooled improvement but individual regressions | G1 or G3 passes and at least one serious regression | no promotion |
| Helps only certain personalities | otherwise, if some personalities show a significant size gain | investigate player-conditioned sizing |
| No meaningful improvement | otherwise | park O3 |

Personalities where size gives no gain (point estimate ≥ 0) are listed in every outcome.
Run: `selfplay run --population F --seed 9941 --blocks 40 --allow-confirm`, then
`selfplay o3read score DIR --model results/p7/o3/model_305_306.json --confirm`, then `selfplay o3read confirm`.
No rule changes after this file is committed.
