# E2-A cold start in six-entrant Sit & Gos: result (confirm seed 479)

Prereg `experiments/e2a_cold_start_prereg.md` (2a46e23). 300 tournaments x 6 seat rotations per field and
arm, every agent fresh each tournament (cold start), paired per block. Payout return = prize per buy-in
(fair share 1.0). Data `results/e2a_confirm_479.json`.

| Field | static (no adaptation) | E1-A | E1-B | cold v2 |
|---|---|---|---|---|
| soft | 1.775 | 1.771 | **1.812** | 1.747 |
| competent | 1.007 | 0.982 | **1.092** | 0.988 |
| deceptive | 1.537 | 1.531 | **1.619** | 1.536 |

Holm over 12 comparisons:
- **E1-B > E1-A in every field**: soft +0.040 [+0.014, +0.067], competent +0.111 [+0.066, +0.155],
  deceptive +0.088 [+0.056, +0.120].
- **E1-B > cold**: competent +0.104, deceptive +0.083 (soft +0.064, not Holm-significant).
- **E1-A vs static: no established difference anywhere** (+0.003 / -0.025 / -0.006 in E1-A's favour or
  against, all p > 0.37). E1-A's opponent model does not pay for itself within one cold-start SNG.
- cold v2 vs E1-A: no established difference anywhere.

Learning curves (descriptive, slot-0 all-in-adjusted bb/100 vs E1-A by hand window): E1-B's edge
is largest in hands 20-100 (competent +45 at 20-50) and gone by hand 100+ (when blinds are high and
play is push/fold, where none of these call-threshold changes act).

## Reading
1. In this simulator a cold-start SNG is too short for E1-A's per-player statistics to help: the
   adaptive and the static E1-A finish the same. The tournament is decided before the model knows much.
2. E1-B's tighter post-flop calling against apparently competent bettors transfers from cash to SNG
   and is *worth more there* (folding preserves tournament life). Its +0.09 to +0.11 per buy-in is the
   first tournament gain over E1-A on fresh seeds.
3. The new cold-start agent (table shrinkage + fold-more-only shift on rarely-betting players) did not
   beat E1-A; v1's "call more vs frequent bettors" was exploited by switchers on the dev seed.
   Faster per-player learning is not where the value is in a 70-120-hand SNG; earlier caution is.

## Caveats
E1-B's competence read keys on showdown frequency, which the PR 17 attack test showed a bluffer can
mimic; the deceptive field here contained such players and E1-B still gained. Standard config only
(1500 chips, 10-hand levels, 50/30/20); no ICM-aware arm in this comparison (ICM0 lives in PR 2).
Confirm seeds 450-499 are now all used.
