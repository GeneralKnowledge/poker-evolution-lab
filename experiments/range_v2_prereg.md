# Weighted-range v2: held-out evaluation (pre-registration)

Status: written 22 Dec, FROZEN at the commit that adds this file. Not run. The user's go is needed before any
held-out seed is used. Milestone 2 of the 22 Dec sequence: "Weighted-range v2 — beats uniform on held-out
evaluation". L1.1 is unchanged (the range model only observes; slot 0 plays `e1b_hu_sc`).

## What was built and how it was chosen (development only)
- Model: `poker/reads/ranges_v2.py`. Action likelihoods are measured from a TRAINING population (real actions,
  real cards from simulator histories, fitting only), smoothed hierarchically, raised to a fitted temperature.
- Training population: the nine Level 1 fields plus m5 adv_changers and adv_changers_fixed (switcher, tilt,
  drifter, feeder). Fitted on dev seeds 78-80 (20 blocks per field, 1.25M actions):
  `results/range_v2_tables.json`, SHA-256 744880c9fb2b4b37e1274e4deff15e91a8ed9d81030d40f3b6717f9eaa7cdfd6.
- Tuning (dev seed 81, training population only): a grid of temperatures 0.3-1.0 and mixing weights 0.3-0.9.
  Rule decided before the report seed: the lowest pooled log loss. Winner: K, temperature 1.0, lambda 0.9.
- Dev report (dev seed 82, training population, `results/range_v2_dev_82_t1.0.json`): minus uniform C −0.54,
  P −0.55, S −0.56, A −0.69, K −0.69 [−0.79, −0.60] nats; K minus current [−0.19, −0.11]; coverage of the
  80/95% sets 0.83/0.96 (current 0.70/0.89); worst training opponent type `random` +0.09 vs uniform.
- No held-out opponent type was played at any point of development.

## Frozen candidate
Arm K of `poker/reads/ranges_v2.py` at this commit, tables file with the SHA-256 above, temperature 1.0,
lambda 0.9, EPS 0.01. Controls: U uniform, C current v1 (`poker/reads/ranges.py`). A, P and S are reported
only.

## Held-out runs
`research/range_v2_eval.py --heldout --temp 1.0 --lam 0.9 --blocks 10`, slot 0 = L1.1:
1. m5 held-out field set (adv_deceivers, adv_mixed), confirmation seed 9910.
2. m7 human-like field set (humanlike, humanlike_mixed), confirmation seed 9911.
Held-out opponent types: human, adv:sizer, adv:randomiser, adv:adapter, adv:mistake. Gates use the rows of those
opponents only (`heldout_types_only`); other opponents at the same tables are reported separately.

## Gates (95% intervals over tournament blocks)
- G1 beats uniform: K − U upper bound < 0, on m5 and on m7 separately.
- G2 beats the current model: K − C upper bound < 0, on m5 and on m7 separately.
- G3 calibrated: pooled over both, the 80% set holds the true hand 75-85% of the time and the 95% set 90-100%.
- G4 no held-out type harmed: no held-out opponent type with mean K − U above +0.10 nats.
Verdict: ACCEPTED as the milestone-2 range model iff G1-G4 all pass. Otherwise not accepted. Nothing is tuned
after the held-out output is read; a failure is diagnosed and any change is a new candidate with new seeds.

Not claimed: anything about playing strength. v2 is an observer; using it in decisions is a separate candidate
with its own frozen confirmation against L1.1.
