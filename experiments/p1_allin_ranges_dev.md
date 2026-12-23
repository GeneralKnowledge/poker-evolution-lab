# P1: opponent-conditioned post-flop shove range on top of L1.1 (dev record)

Status: **dev, not confirmed**. L1.1 frozen; nothing here is promoted. Programme priority 2 (user, 22 Dec 19:19Z).

## Range only (no decisions changed)
`research/p1_allin_ranges.py`: at each post-flop decision where L1.1 faces an all-in, record L1.1's own range for the
shover (pre-flop width x board keep) and score it against the actual holdings (truth used for fitting/scoring only).
Fit on dev 101-102 (5,670 spots), evaluate on dev 103 (2,952 spots, 11 fields):

| model | mean modelled - true equity | mean abs error | MSE |
|---|---|---|---|
| L1.1 | +0.122 | 0.242 | 0.1025 |
| keep multiplier per public cell (street, bet/raise/check-raise, shover aggression, size, stage) | +0.005 [-0.005, +0.015] | 0.182 | 0.0751 |
| same + bluff/draw share (polarised) | +0.010 | 0.188 | 0.0727 |

Polarised adds nothing, so the keep model is used (`poker/agents/data/p1_shover_keep_v0.json`). The residual by field
(stations / passive / fit-or-fold +0.08..+0.12, loose-aggressive -0.06) is not fixable from one SNG of public stats:
L1.1's aggression estimate stays near its prior (confidence ~0.3, field means 0.43-0.56).

## Decision candidate `e1b_hu_ar` (L1.1 + corrected shover keep; L1.1's calling rule unchanged)
Level 1 gate, candidate mode vs L1.1, 100 blocks x 9 fields (payout buy-ins/SNG, pooled per contract):

| variant | seed | pooled payout | chips bb/SNG | fields | probe P3 (fold - 1-MDF vs L1.1, upper bound <= 0.02) |
|---|---|---|---|---|---|
| unguarded | 104 | +0.042 [+0.023, +0.061] | +0.6 n.s. | all >= 0; competent +0.147 | fail: bets < 0.4 pot +0.10..+0.125 |
| unguarded | 105 | +0.041 [+0.022, +0.060] | +0.66 [+0.04, +1.28] | weak_mixed -0.022 (LB -0.062); competent +0.154 | fail (same bucket) |
| unguarded, M5 adversarial fields | 105 | fields +0.050 / +0.127 / +0.031 / +0.017 | | | |
| guard v1 (raise-to based; wrong measure) | 106 | +0.020 [+0.003, +0.037] | -0.05 | all >= 0 | fail: < 0.4 still +0.06..+0.08 |
| **price guard** (call < 0.4 pot keeps L1.1 range) | 107 | **+0.016 [+0.005, +0.028]** | +0.09 n.s. | all >= -0.010; competent +0.084 | < 0.4 fixed (-0.007..+0.006); 0.85-1.15 +0.017..+0.037, 0.6-0.85 up to +0.024 |

Fold rate facing small (< 0.4 pot) heads-up all-ins: L1.1 0.27, unguarded/guard v1 0.40.

SNG exploiter table, dev 108, 60 blocks x 9 fields, what each exploiter costs the target vs `balanced` (payout):

| target | x1 size reader | x2 over-fold attacker | x3 trap |
|---|---|---|---|
| L1.1 | +0.021 [-0.020, +0.061] | +0.022 [-0.017, +0.061] | -0.018 |
| unguarded | +0.040 [+0.000, +0.079] | **+0.045 [+0.005, +0.084]** | -0.002 |
| price guard | +0.034 [-0.005, +0.073] | +0.027 [-0.011, +0.065] | -0.011 |

(Not paired across targets; intervals overlap.) Reading: the unguarded correction folds too much to cheap all-ins
and the over-fold attacker roughly doubles its take; the price guard removes most of that at the cost of about
two thirds of the gain. The remaining P3 excess (pot-size bets, +2.7 points) is folding more to pot-size shoves,
which is the intended effect of a narrower shove range; MDF ignores the bettor's range.

Seeds used: dev 101-108.
