# RP1: variance reduction for Sit & Go payout estimates (pre-registration, DRAFT)

Status: FROZEN (this commit), before seed 9920 is played. Dev measurements (seeds 360, 361) are exploratory and are listed in
`experiments/rp1_variance_dev.md`. This file is frozen, unchanged by the confirmation results, before seed 9920
is played.

## Question

How much do all-in expectation and chance-node AIVAT shrink the intervals of the lab's SNG payout
estimates, measured against the design we already use (the same cards for every seat rotation and every arm)?
Do the corrected estimates agree with the raw ones?

Diagnostic and methodological only. No agent changes, no promotion, L1.1 untouched.

## Estimators (research/aivat.py, parameters frozen before any variance was measured)

| Name | What it subtracts from the realised payout |
| --- | --- |
| raw | nothing |
| allin | at every all-in runout: V(actual runout) - mean of V over 24 alternative runouts; V = equity at the end of the hand (busted players paid their place, the rest by ICM) |
| board | allin, plus at every board deal followed by betting: W(actual cards) - mean of W over 8 alternative cards; W = ICM of (stack behind + showdown share of the chips invested so far), share from 40 sampled runouts (exact for one missing card) |
| deal | board, plus at every hole-card deal: W(actual holes) - mean of W over 8 alternative deals |

Every correction has expectation zero whatever V and W are, because the actual cards and each alternative are
independent uniform draws from the cards not yet dealt. This is the chance-node part of AIVAT; its action-node
part needs agents' action probabilities, which our agents do not expose, so it is not measured.

## Designs and data (confirmation)

1. Cross-play (instrument B format): the 10-agent roster v1 (research/crossplay.py), 3v3 alternating seats,
   seed 9920, 30 blocks per pair (45 pairs). Statistics: 45 cells d_ij and 10 aggregates S_i.
2. Level 1 gate pair: L1.1 (`e1b_hu_sc`) against E1-A (`mathematical`) on the nine Level 1 fields, seed
   9920, 30 blocks per field. Statistics: 9 per-field paired differences and the pooled difference.

## Measurements (the user's three, plus effective sample size)

- M1 variance reduction from all-in expectation: var(raw) / var(allin) per statistic.
- M2 additional reduction from chance-node AIVAT: var(allin) / var(board) and var(board) / var(deal).
- M3 agreement: corrected mean - raw mean per statistic, interval over blocks, z-score.
- Effective sample size multiplier = var(raw) / var(estimator); interval width ratio = its square root.
- Compute cost: seconds of CPU per tournament for the corrections.

Variance is over tournament blocks (each block = one deal sequence played in all six rotations), the unit every
lab interval already uses.

## Decision rules (fixed before the confirmation)

An estimator PASSES if all of these hold on the confirmation data:

- A1 agreement: the standard deviation of its shift z-scores over the 45 cells is between 0.7 and 1.3, no cell
  has |z| > 4, and the pooled gate shift and every aggregate S_i shift have |z| < 3.
- A2 gain: median variance ratio over the 45 cells >= 1.2, AND median over the 10 aggregates >= 1.2, AND the
  pooled gate variance ratio >= 1.2.

The chosen estimator is the simplest passing one (order allin, board, deal) whose median cell variance ratio is
within 5% of the best passing estimator. If none passes, B and later runs keep raw payout.

The chosen estimator becomes B's primary statistic, with raw reported beside it. It is offered to other poker
threads as a reporting option; it does not change any frozen prereg already running.

## Seeds

Dev: 360 (cross-play histories, 15 blocks), 361 (gate pair, 20 blocks). Confirmation: 9920 (this file).
Instrument B's own frozen run will use 9921.
