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
