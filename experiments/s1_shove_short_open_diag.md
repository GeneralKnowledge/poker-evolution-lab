# S1 diagnostic: shove instead of a short first-in open, whole tournaments (seed 9921)

Diagnostic only (user 24 Dec 15:31). L1.1 is unchanged and nothing is promoted. A positive result only
justifies testing the same change across the nine Level 1 fields. Code: research/s1_shove_diag.py. Results:
results/s1/s1_T1-icm.json, s1_T1-payout.json. Histories: project files poker-crossplay/s1.

## Design

- Variant: frozen L1.1 with one decision changed. When L1.1 is first to act preflop (nobody has raised or
  called), 4-6 players are dealt in, the effective stack is 10-20 bb, and L1.1 chooses a raise smaller than
  all in, that raise becomes all in. Every other decision is L1.1's own.
- Control: frozen L1.1. Its tournaments are the stored B histories.
- Same 3v3 lineup, seed 9921 deals, agent seeds, seating and six rotations as B, so every variant tournament is
  paired with its control. Until the rule first fires the two are identical (checked: every tournament where it
  never fired reproduced B's digest).
- Payout per seat of L1.1's three slots minus 1 buy-in, variant minus control. Raw and with the RP1 estimators
  (all-in expectation, board-card AIVAT). Chips = all-in-adjusted bb per seat, as in B. 95% intervals over
  60 blocks.

## Result

| | vs T1-icm | vs T1-payout |
|---|---|---|
| Payout per seat, board estimator (primary, as in B) | **+0.083 [+0.052, +0.114]** | **+0.073 [+0.037, +0.109]** |
| Payout per seat, raw | +0.151 [+0.093, +0.209] | +0.048 [-0.004, +0.098] |
| Payout per seat, all-in expectation | +0.087 [+0.053, +0.120] | +0.064 [+0.026, +0.104] |
| Chips per seat (all-in adjusted bb) | **+1.64 [+0.99, +2.27]** | **+0.83 [+0.40, +1.26]** |
| L1.1 slots' raw payout per seat, control -> variant | -0.263 -> -0.112 | -0.077 -> -0.029 |
| Rule fired | 2,218 times (6.2 per tournament, 5% of L1.1's hands) | 2,928 (8.1 per tournament, 5.5%) |
| Tournaments where it fired | 324 of 360 | 344 of 360 |
| Tournaments whose finishing order changed | 303 of 360 | 298 of 360 |

Outcome: **payout and chips improve against both T1s.** By your table that is the first case: in these 3v3
games the leak matters at tournament level, not just under end-of-hand ICM. With the board estimator the
variant closes about a third of the T1-icm gap (B: +0.230) and most of the T1-payout gap (B: +0.093).

Raw and corrected estimates differ more than usual against T1-icm (+0.151 vs +0.083, z = 2.4 for the paired difference,
inside RP1's |z| < 3 agreement limit). Both are unbiased; the variant creates many more all-ins, so raw payout carries more all-in
luck. The corrected figure is the primary one, as fixed for B.

## Why this is not F1, and what it does not show

- F1 changed more: it shoved or FOLDED every first-in hand when short (a push/fold range), from any position
  except the small blind, and lost payout in all nine Level 1 fields. S1 changes only hands L1.1 already chose
  to open, and only 4-6 handed at 10-20 bb. The attribution found the same split: shoving L1.1's opening hands
  gains, shoving its folding hands does not.
- Opponents here are T1 policies that re-shove often over short opens (T1-icm) or fold often (T1-payout), plus
  L1.1's own teammates. Whether the change helps against the Level 1 fields (fit-or-fold, deceptive and others,
  where F1 lost most) is untested.
- One seed, the benchmark seed; no preregistration, because this was a diagnostic of the attribution.
