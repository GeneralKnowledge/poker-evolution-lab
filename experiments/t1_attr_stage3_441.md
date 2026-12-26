# T1-icm attribution stage 3: which pre-flop decisions lose to weak tables (dev 441, 2026-12-26)

Thread "Rebuild the poker bot around T1-icm"; user go 22:06Z. Funnel stage 3, plan `experiments/gate/t1_attr_stage3.json`
(pilot = stage 2 on 440). Design as stage 2 (`experiments/t1_attr_stage2_440.md`): T1-icm with L1.1 deciding at one
pre-flop sub-node (`poker/agents/t1_swap.py`), same deals for every arm, 50 blocks x 6 rotations per field and arm,
10 fields, raw payout (AIVAT scoring skipped: ~2 h for 8 arms). Runtime 20 min on 4 cores (planned 40).
Report `results/t1attr2/report_441.json` (`research/t1_swap_report.py`); histories `/mnt/project-files/poker-t1/s3-441/`.
Validity: 80/80 runs finished, every swap arm diverged from T1-icm, `pre_all` replicates 440 (same sign, similar size).

Sub-nodes (L1.1 decides there, T1-icm everywhere else): `pre_firstin` nobody else has called or raised;
`pre_limp` others only limped; `pre_raise` facing a raise that is not all in; `pre_allin` facing an all-in raise;
`pre_short` every pre-flop decision with stack <= 15 bb; `pre_deep` > 15 bb.

## Results (arm minus T1-icm, buy-ins/SNG; 95% interval over blocks)

| Field | all pre-flop | first in | vs limp | vs raise | vs all-in | <= 15 bb | > 15 bb |
|---|---|---|---|---|---|---|---|
| soft | +0.06 | 0.00 | -0.05 | +0.05 | -0.07 | 0.00 | +0.06 |
| competent | **-0.19** | -0.07 | -0.07 | **-0.18** | -0.07 | -0.12 | -0.08 |
| deceptive | **+0.22** | +0.08 | +0.08 | **+0.20** | +0.04 | **+0.19** | +0.08 |
| weak station | +0.11 | -0.02 | +0.03 | -0.03 | -0.06 | -0.04 | +0.06 |
| weak passive | +0.11 | +0.01 | +0.02 | +0.01 | +0.02 | +0.06 | +0.11 |
| weak LAG | +0.09 | **-0.10** | -0.02 | +0.10 | -0.06 | +0.01 | +0.06 |
| weak fit-fold | **+0.61** | +0.13 | +0.11 | **+0.19** | +0.05 | **+0.25** | **+0.29** |
| weak beginner | +0.11 | +0.05 | +0.14 | +0.09 | +0.10 | +0.11 | +0.06 |
| weak mixed | **+0.21** | -0.04 | -0.07 | +0.06 | -0.08 | -0.05 | **+0.14** |
| five T1-icm | **-0.36** | **-0.37** | +0.06 | +0.09 | +0.05 | -0.04 | **-0.17** |
| **Pooled Level 1** | **+0.148 [+0.097, +0.198]** | +0.006 [-0.033, +0.045] | +0.019 [-0.021, +0.059] | **+0.053 [+0.005, +0.101]** | -0.014 [-0.046, +0.018] | **+0.046 [+0.011, +0.081]** | **+0.087 [+0.041, +0.133]** |

## Reading

- Replication: L1.1's pre-flop inside T1 gains +0.148 pooled on 441 (+0.125 on 440); fit-fold +0.61 (+0.66).
- **No single situation carries it.** The four situation swaps add to about +0.06 of the +0.148. The biggest is
  facing a raise that is not all in (+0.053, fit-fold +0.19, deceptive +0.20, competent -0.18). First in, vs limps
  and vs all-ins are each about 0 pooled. So the loss is in how T1's pre-flop decisions fit together (what it opens
  and then how it continues), not one bad rule.
- **By depth it adds up:** <= 15 bb +0.046, > 15 bb +0.087 (sum +0.133 ~ +0.148). Most of the weak-table loss is
  deeper-stacked pre-flop play, early in the tournament, where T1 had little training signal against weak players.
- **T1's first-in play is what beats strong tables:** swapping it for L1.1's costs -0.37 at the T1 table (and
  -0.07 vs competent). It must be kept.
- Scaling condition (plan): `pre_deep` carries >= half of `pre_all` pooled; `pre_raise`, `pre_short`, `pre_deep`
  each >= 0.15 in fit-fold. Met for depth, not for a single situation.

## What it means for the roadmap

- The first T2 change is T1's pre-flop play against weak tables, especially deeper than 15 bb and facing raises,
  while keeping its first-in play and its post-flop play. Because no single rule carries it, the natural fix is
  training (Experiment 3: Level 1 programs in the league, payout objective), not a hand-written pre-flop patch.
- A cheap reference worth keeping: "T1 post-flop + L1.1 pre-flop" is about equal to L1.1 on weak tables (+0.148
  vs L1.1's +0.123 lead on 440, different seeds) and loses much less to strong ones. It is a diagnostic, not a
  candidate.
- Caveats: one dev seed per stage, raw payout, intervals per field are wide (~+/-0.15).
