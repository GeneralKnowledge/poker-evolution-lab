# B1: does the range specialist improve when it hears the opponent reader? (EXPLORATORY, dev seeds 444-447)

Experiment B1 of the cooperating-specialists plan (docs/plan_poker_intelligence.md, PR 3). Communication = the P2
per-opponent reader (k = 5, public actions only) tells E1-A's calibration layer how often the player who bet bets in
that spot (q). Control = the same layer without the message (`mathematical_cal`, PR 11). E1-A itself frozen.

## Calibration (post-flop decisions facing a bet; fit seed 444, check seed 445, ~13K decisions each)
| check seed 445 | raw E1-A | calibrated, no message | calibrated + reader belief |
|---|---|---|---|
| calibration error | 0.111 | **0.0097** | 0.0130 |
| MSE | 0.0899 | 0.0700 | 0.0692 |
| soft-table bias | +0.028 | -0.047 | -0.058 |

The reader's belief adds a little discrimination (MSE -0.0008) but makes calibration slightly worse and the soft-table
over-correction larger. Bet frequency does not separate soft from competent tables (mean q: soft 0.24, adversarial
0.22, styles 0.50, 5xE1-A 0.52): a random or calling-station bettor bets rarely but with a weak range.

## Play (paired, 1000 decks x 6 rotations per table per seed, seeds 446/447)
| comparison | soft | styles | adversarial | 5xE1-A | pooled bb/100 |
|---|---|---|---|---|---|
| with message - without | -2.9 | +1.5 | -1.0 | +6.2 | **+1.0 [-4.8, +6.7]** |
| without message - E1-A | -21.9 | +46.4 | -9.6 | +36.1 | +12.7 [+2.0, +23.4] |
| with message - E1-A | -24.8 | +47.9 | -10.7 | +42.3 | +13.7 [+2.5, +24.8] |

## Reading
- B1 answer: **no measurable benefit from this message** (+1.0, CI spans 0); not a reason to add the link.
- The calibration layer's gain over E1-A replicates on new seeds (+12.7 vs PR 11's +15.5), and so does its soft-table
  loss: the fixed shift over-corrects against weak bettors.
- What the range specialist needs is evidence about the bettor's *range strength* (showdown hands after bets, bet-fold
  frequency), not how often they bet. That is a different message, not a retune of this one.

Reproduce: `research/b1_opponent_calibration.py` (collect / fit / match), table `results/b1_calibration_table.json`.
