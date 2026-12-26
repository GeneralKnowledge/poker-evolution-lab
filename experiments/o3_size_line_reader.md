# O3-read: do opponents' bet sizes and lines tell their hands? (read-only, dev)

Parent: frozen L1.1 (`e1b_hu_sc`). Nothing here changes a decision. Third opponent-model step after O1 (fixed-mixture
observer, read-only) and O2 (observer as L1.1's equity input, not accepted). The main lab thread confirmed no overlap:
its P1 shover keep table covers all-in shoves only, and its next job is our own sizing.

## Why

PUB (seed 9943, `experiments/pub_hiit_result.md`) found that L1.1 gets +0.36 bb per call/fold decision from behaviour,
but that bet size moves its equity in 0% of counterfactuals, check-raise barely moves it, its ranges have worse log loss
than "any two cards", and the remaining oracle gap (+0.44) sits in heads-up post-flop spots and all-in calls.
The Alien track found (AX3, dev) that a player's own line predicts their next action far better than running stats.
The question here is narrower: does size and line information say something about the cards?

## Reader (`selfplay/investigate/o3read.py`, CLI `python -m selfplay o3read fit|score`)

A likelihood reader over all 1,326 combos. Levels, each adding to the previous:

| Level | Uses |
|---|---|
| prior | nothing (uniform over live combos) |
| P | preflop action (open, 3-bet, call a raise, limp, check), over starting-strength deciles |
| T | post-flop action type per street (check, call, bet, raise) |
| TS | bet/raise size bucket (small < 0.6 pot, medium ≤ 0.9, big, all-in) and call price bucket |
| TSL | line: initiative from the previous street, check-raise |

Each action multiplies a combo's weight by P(class | cell) / P(class | street), class = the combo's hand class on that
street's board (air, draw, weak pair, top pair or overpair, two pair/trips, straight or better). Tables are counts from
the actual holdings of every non-L1.1 player, smoothed toward the street base rate (20 pseudo-counts).

Scored at L1.1's own call/fold decisions facing a post-flop bet, for every opponent still in, against L1.1's own
stated ranges (widths/keeps from its decision record, made explicit as in O1/PUB), on the same rows:
log loss and 80% coverage of the actual holding; our equity against the ranges vs the true equity against the
actual holdings (bias, mean absolute error). Also a threshold-swap chip value (call iff the reader's equity ≥ L1.1's
required equity, value against the actual holdings), which is an indication only: it ignores raises, later streets
and uncalled excess.

## Plan (fixed before seed 307 is scored)

- Fit on dev seeds 305 and 306 (five gated PUB populations, 20 blocks each). Evaluate on dev seed 307 (same
  populations, fresh deals). All dev; held-out and confirmation seeds are not touched.
- R1 (size and line carry hand information): TSL − T log loss < 0 with the 95% CI upper bound < 0, pooled.
  Also reported separately: TS − T (size) and TSL − TS (line).
- R2 (better than L1.1's own ranges): TSL − L1 equity MAE < 0 with the CI upper bound < 0, pooled.
- Reported: by street, heads-up, facing all-in vs not, and the threshold-swap value vs L1.1.
- Caveat fixed in advance: fit and evaluation use the same opponent programs (familiar opponents). A pass here is a
  dev lead; a confirmation would need a fresh confirmation seed and unfamiliar opponents, and only then a separate
  decision candidate.

## Result (dev seed 307, scored after the plan above was pushed at 2696231)

Fit: 199,563 actions by non-L1.1 players on dev seeds 305–306. Evaluation: 4,929 L1.1 call/fold decisions facing a
post-flop bet on dev seed 307 (5 populations, 20 blocks each), every opponent still in. 95% cluster bootstrap CIs.

| Ranges | Log loss (nats) | 80% coverage | Equity bias | Equity MAE | Threshold-swap value, bb/decision |
|---|---|---|---|---|---|
| Any two cards | 6.96 | 1.00 | +0.193 | 0.284 | 2.07 |
| **L1.1 (its own widths/keeps)** | **8.63** | **0.48** | +0.043 | 0.215 | 3.13 |
| P (preflop action) | 6.73 | 0.83 | +0.134 | 0.252 | 2.42 |
| T (+ action type) | 6.47 | 0.81 | +0.038 | 0.208 | 3.53 |
| TS (+ size) | 6.29 | 0.82 | +0.041 | 0.165 | 3.89 |
| TSL (+ line) | 6.29 | 0.82 | +0.042 | 0.167 | 3.84 |

L1.1's actual stated equity (its own Monte Carlo, from the record) has MAE 0.214, the same as its explicit ranges.

- **R1 passes, but it is all size.** TSL − T log loss −0.182 [−0.206, −0.159]. Size alone (TS − T): −0.182
  [−0.209, −0.157], equity MAE −0.042. Line adds nothing (TSL − TS log loss +0.000 [−0.007, +0.007]; equity MAE
  slightly worse, +0.002), so initiative and check-raise, as coded here, carry no extra hand information.
- **R2 passes.** TSL − L1.1 equity MAE −0.048 [−0.054, −0.042]; against L1.1's stated equity −0.048
  [−0.054, −0.042]. Log loss is 2.34 nats better than L1.1's ranges, and 0.68 better than any two cards
  (L1.1's ranges are 1.66 worse than any two cards).
- Threshold-swap value, TSL vs L1.1: +0.70 bb per decision [+0.51, +0.89] (TS +0.75). An indication only (see above).
- By street, size helps everywhere (TS − T log loss: flop −0.21, turn −0.13, river −0.15). Facing an all-in, the
  equity bias falls from +0.152 (L1.1) to +0.053 (TS), consistent with the main lab's P1 shover table.
- **By population**: size helps in four of five (TS − T −0.17 to −0.28) and not at all in `personalities`
  (+0.06 [−0.02, +0.15]), whose context-dependent personas use sizes differently. The tables are pooled over all
  opponents; a size reading that is right on average can be wrong for one player. TSL still beats L1.1's equity
  there (−0.024 [−0.041, −0.008]).
- Opponents' size tells are strong in these fields: a small flop bet is 74% air (all players, fit data), a big one 17%;
  a small turn bet 50% air, a big one 9%.

## What this shows and doesn't

- Opponents' bet sizes carry real hand information that L1.1 throws away, and a simple reader that uses them is much
  better calibrated than L1.1's ranges and gives more accurate equity at L1.1's facing-bet decisions.
- Dev, familiar opponents only (fit and evaluation use the same opponent programs on different deals). Not shown:
  that it holds on a fresh confirmation seed, against unfamiliar opponents, or that it wins chips or payout in play.
  The value column ignores raises, later streets and ICM.
- Next, each a separate step: (1) a read-only confirmation on a fresh confirmation seed with unfamiliar opponent
  fields; (2) only then a decision candidate that uses the size-aware ranges as L1.1's equity input, with the main lab's
  price guard and the exploiter gate, because a size-reading agent invites size manipulation.

Files: `results/p7/o3/` (fitted model, per-population and pooled scores).
