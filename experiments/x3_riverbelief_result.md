# X3 result: river belief candidate FAILS the Level 1 no-harm screen (seed 9930)

Prereg: `experiments/x3_riverbelief_prereg.md` (frozen cda302a). Run exactly as preregistered, 600 blocks x 9 fields,
candidate `e1b_hu_rb` vs L1.1 `e1b_hu_sc`. Outputs `results/x3/level1_9930.json`, `level1_9930_probes.json`,
`divergence_9930.json`. Histories (not committed) were in /home/user/x3/h9930. Seed 9930 is spent.

## Verdict: FAIL (no harm not shown). L1.1 unchanged; candidate not promoted.

| Check | Result | Pass |
|---|---|---|
| Pooled payout, lower bound > -0.02 | -0.003 [-0.009, +0.003] buy-ins/SNG | yes |
| Pooled chips, lower bound > -1 bb | -1.94 [-2.26, -1.63] bb/SNG | **no** |
| Every field payout lower bound > -0.05 | weak_beginner -0.043 [-0.061, -0.025] | **no** |
| Powered slices (10 bb/100) | 81 slice failures, mostly weak_beginner, weak_station, weak_mixed, soft | **no** |
| Probes P1, P3 vs L1.1 | pass | yes |
| Improvement claim (pooled payout lower bound > 0) | no | - |

Per field (payout diff buy-ins/SNG; chips diff bb/SNG):

| Field | Payout | Chips |
|---|---|---|
| soft | -0.014 [-0.032, +0.004] | -3.24 [-4.42, -2.06] |
| competent | +0.002 [-0.012, +0.017] | -0.26 [-0.74, +0.23] |
| deceptive | -0.005 [-0.021, +0.011] | -1.59 [-2.35, -0.83] |
| weak_station | +0.005 [-0.014, +0.023] | -4.36 [-5.51, -3.21] |
| weak_passive | +0.014 [-0.006, +0.035] | -1.30 [-2.20, -0.41] |
| weak_lag | -0.003 [-0.011, +0.006] | -0.61 [-1.28, +0.06] |
| weak_fitfold | +0.024 [+0.012, +0.036] | +0.91 [+0.57, +1.25] |
| weak_beginner | -0.043 [-0.061, -0.025] | -5.32 [-6.45, -4.19] |
| weak_mixed | -0.003 [-0.021, +0.015] | -2.45 [-3.44, -1.47] |

## How often it changed play (descriptive)

Every paired tournament matches L1.1 until its first difference, and every first difference in all 9 fields is a river
check where L1.1 bet (no other kind of departure). Share of tournaments with at least one: soft 33%, competent 17%,
deceptive 20%, station 50%, passive 43%, lag 20%, fitfold 19%, beginner 42%, mixed 39%.

## Reading (post hoc, not tested)

Chips fall in 8 of 9 fields, most against wide callers (station, beginner, mixed, soft); the only gain is against
fit-or-fold players, who were not paying off the bets anyway. Against Slumbot, calls carried information and the
continuing range was strong; against Level 1 fields many players call river bets with weak hands, so checking gives
up value. The rate-matched likelihood uses each opponent's continue rate, but it still assumes that callers are
stronger than folders, and an SNG field's calls are much noisier than Slumbot's. Whatever helps against a balanced
heads-up bot does not transfer to this setting as built. Any follow-up is a new candidate with its own dev work and
a fresh seed; nothing here is tuned.

## Decision (user, 2026-12-25 10:30Z): X3 rejected, no promotion

The payout pass does not offset the failed chip, per-field and slice gates. Recorded as a clean negative:
a generic, potential-aware hand-level belief improves opponent-hand inference against Slumbot, but using it to suppress
L1.1 river value bets harms chip results across the tested Level 1 fields. The belief stays as an observer and
diagnostic (M1/M3 kept as an observer research result); `e1b_hu_rb` is rejected as a strategy; L1.1 unchanged.

Two modelling shortcuts in the candidate's decision rule, beside the likelihood question (user review):
1. EV(check) is check-down equity x pot. It gives no value to checking out of position and then facing a bet, which
   the offline X2 split modelled (part ii) but the candidate did not.
2. EV(bet) treats every continuing hand as a call; raises are not valued separately.
So a failure here cannot be pinned on the likelihood alone. The wide-caller explanation (a station's calls say less
about strength than a balanced bot's, and matching the overall continue rate does not pick the right continuing hands)
is a hypothesis. Next: validate the belief as a read-only observer on Level 1 fields before any new strategy.
