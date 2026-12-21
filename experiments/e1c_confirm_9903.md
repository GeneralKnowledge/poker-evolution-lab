# E1-C confirmation (seed 9903) — result

Pre-registration: `experiments/e1c_prereg.md` + amendment 1 (seed 9902 spent; 300 blocks x 6 rotations per
arm per field; non-inferiority margin M = 0.05 buy-ins per field; E1-C must beat E1-B+HU pooled by >= 0.02
with lower 95% bound > 0). Nothing was changed during the run. All nine tables reported.
Data: `results/e1c_confirm_9903.json`, decision `results/e1c_report_9903.json`, stack slices
`results/e1c_9903_slices_*.json` (descriptive). Unit = paired tournament block; pooled = 0.5 x mean(soft,
competent, deceptive) + 0.5 x mean(6 Weak Player League tables).

Pooled intervals (correction, 21 December 14:2x): every field uses seed 9903 and the same block indices,
so block t shares its card sequence across fields. Pooled intervals are now computed by pooling inside
each block first, then taking the interval over the 300 blocks (`e1c_report.py --hist`), which keeps the
cross-field covariance. The first version added field variances as if independent; its intervals are kept
as `pooled_independent` in the report JSON. The correction widens intervals slightly and changes no
decision (E1-B+HU - E1-A +0.209 [+0.194, +0.224]; E1-C - E1-B+HU -0.035 [-0.054, -0.016]).

## Decision

**E1-B + heads-up fix is the Level 1 reference. E1-C is not adopted.**

- Step 1 (E1-B+HU vs E1-A): PASS. Pooled +0.209 [+0.195, +0.223] buy-ins; ahead on all nine tables.
- Step 2 (E1-C vs E1-B+HU): FAIL. Pooled -0.035 [-0.054, -0.016]; non-inferiority fails on soft,
  deceptive, weak_passive, weak_fitfold, weak_mixed.

## Payout (buy-ins per tournament, 95% CI)

| Table | E1-B+HU - E1-A | E1-C - E1-B+HU |
|---|---|---|
| soft | +0.156 [+0.12, +0.19] | -0.015 [-0.06, +0.03] |
| competent | +0.236 [+0.19, +0.28] | **+0.154 [+0.10, +0.21]** |
| deceptive | +0.274 [+0.24, +0.31] | **-0.182 [-0.23, -0.13]** |
| weak station | +0.038 [+0.02, +0.06] | +0.023 [-0.01, +0.06] |
| weak passive | +0.191 [+0.15, +0.23] | -0.014 [-0.05, +0.03] |
| weak LAG | +0.165 [+0.13, +0.20] | -0.007 [-0.04, +0.03] |
| weak fit-or-fold | +0.376 [+0.33, +0.43] | **-0.325 [-0.39, -0.26]** |
| weak beginner | +0.178 [+0.14, +0.22] | +0.034 [-0.00, +0.07] |
| weak mixed | +0.232 [+0.20, +0.27] | -0.043 [-0.08, -0.00] |
| pooled | +0.209 [+0.194, +0.224] | -0.035 [-0.054, -0.016] |

## Chip EV (all-in-adjusted bb per tournament, 95% CI)

| Table | E1-B+HU - E1-A | E1-C - E1-B+HU |
|---|---|---|
| soft | +5.8 [+4.2, +7.4] | -2.4 [-4.4, -0.5] |
| competent | +6.6 [+5.2, +8.0] | +2.8 [+1.7, +3.9] |
| deceptive | +6.1 [+5.0, +7.3] | -3.2 [-4.7, -1.7] |
| weak station | +3.6 [+2.4, +4.8] | +1.0 [-0.2, +2.2] |
| weak passive | +6.8 [+5.4, +8.2] | +0.5 [-0.6, +1.6] |
| weak LAG | +6.1 [+3.7, +8.4] | -5.5 [-7.6, -3.3] |
| weak fit-or-fold | +6.7 [+5.5, +7.8] | -4.5 [-5.5, -3.5] |
| weak beginner | +7.9 [+6.0, +9.8] | +0.8 [-0.9, +2.6] |
| weak mixed | +8.2 [+6.5, +9.9] | -1.4 [-2.8, +0.0] |

## Where ICM0 helps and hurts (descriptive, not a gate)

E1-C - E1-B+HU chip EV in bb/100 within each effective-stack band (largest covering stack at our first
preflop action), * = 95% CI excludes 0:

| Table | 0-5 | 5-10 | 10-15 | 15-25 | 25-40 | 40-60 | 60+ |
|---|---|---|---|---|---|---|---|
| soft | -6* | -11* | -13* | +2 | -3 | -1 | -6 |
| competent | +2 | +11* | +4 | 0 | +5 | +9* | +10* |
| deceptive | -9* | -19* | -17* | -3 | +4 | +7 | -3 |
| weak station | -4 | -18* | -15 | +1 | +17* | +6 | +2 |
| weak passive | -10* | -20* | -14* | +8* | +10* | +8* | +5* |
| weak LAG | +16 | -17* | -19* | -2 | -7 | -3 | -29* |
| weak fit-or-fold | -17* | -27* | -20* | -1 | +1 | 0 | +3 |
| weak beginner | -3 | -10* | -15* | +9 | +1 | +5 | +6 |
| weak mixed | -9* | -20* | -18* | +3 | +4 | +4 | -1 |

- ICM0's losses sit below 15 bb effective, on every table except competent. Above 15 bb it is neutral or
  slightly positive at the passive tables.
- The short-stack losses appear whether the stack got short through pots or through blind increases
  (approximate split, E1-C - E1-B+HU, 0-15 bb, bb/100): fit-or-fold -23 pots / -22 clock, deceptive -17 /
  -18, competent +15 / +27. So the problem is the short-stack strategy itself, not clock awareness.
- Hypothesis for the ICM0 diagnostic (dev seeds only): the push/fold chart (<= 12 bb) and the ICM
  all-in utility are tuned for opponents who call correctly; against players who over-fold, over-call or
  misrepresent, they give up chips. Ablations ready: `icm0_hu:push_bb=0`, `icm0_hu:commit=9`,
  `icm0_hu:call_scale=1.5`.

## Not covered here

- The stack-band view uses one convention per hand (largest covering stack at our first preflop action).
  The full per-decision breakdown against each opponent, including the postflop largest and smallest
  covering stacks, needs the situation object (step 2A). It supports the hypothesis that ICM0's
  short-stack play is the cause; it does not yet show which decisions or opponent-stack relationships.
- ICM0 stays experimental, not default. Short-stack ablations parked.

- Exploitability of E1-B+HU (Level 1 probes) not yet measured.
- `research/stack_depth.py` (fixed 6/15/30/60 bb runs) written, not run.
