# Milestone 5 audit: L1.1 first-in decisions (dev seed 96, exploratory)

**Caveat added after F1 (experiments/f1_dev.md):** acting on finding 2 LOST tournament payout on the Level 1
fields at every cutoff. The grid's regret is relative to its own responder population and end-of-hand ICM; it
must not be read as the cost of these decisions in the fields L1.1 is judged on.

`research/stack_suite.py --grid open` (new grid; nothing else in the suite changed), output
`results/m5_open_audit_96.json`. L1.1 (`e1b_hu_sc`) first in (everyone before folds) at HJ / CO / BTN / SB,
own stack 5 / 8 / 11 / 15 / 20 bb (others 16-30 bb), 12 hands from strong to weak, antes 1/8 bb, six left and
bubble, responders tight / calling station / aggressive: 1,260 spots. Each root action (fold, open 2.2 bb, all
in, and complete from the SB) valued by 200 rollouts of the hand with L1.1 playing on; value = end-of-hand ICM
equity (and chips). L1.1's own choice sampled 10 times. Limits as for the suite: end-of-hand ICM, not the
rest of the tournament; no player images; rollouts treated as independent in the "clear" test.

## Findings
1. **L1.1 ignores its own stack when first in.** From 8 to 20 bb its choices are identical (open 2.2 bb in
   225 of 252 spots, fold 27); only at 5 bb does it sometimes shove (66 of 252). It never shoves first in from
   8 bb up.
2. **Opening small when all in is better is 65% of all first-in ICM regret** (559 spots). Open instead of
   fold is 18% (mostly at the bubble), fold instead of all in 6%, open instead of complete (SB) 6%.
3. **Depth and stage:** regret peaks at 8 bb (0.064 buy-ins per spot, half the spots a clear mistake) and is
   higher at the bubble (0.061) than six left (0.038). It is still 0.039 at 20 bb.
4. **Opponents decide which action is right:** against tight and aggressive responders all in is best in 73-82%
   of spots and L1.1's regret is 0.056-0.069; against a calling station opening is usually best and regret is
   only 0.018. A fixed shove rule would be wrong against stations; the candidate must keep that in view.
5. **Small blind with the big blind to act:** L1.1 opens 2.2 bb in 264 of 360 SB spots; the best action is all in
   (216) or completing (86). Completing is never chosen. This is a different decision (one player left to act,
   limp available) and stays a separate candidate.

This matches P7's self-play lead (open-then-fold when short: raises at 7-15 bb, folds to a re-raise) and
shows it is the dominant first-in error, not only a reraise-response problem.

## Candidates (separate, one at a time)
- F1 (first, smallest): first in, not from the small blind, effective stack at most X bb -> all in or fold
  by the push/fold width already used for opponents' shoves (icm0.shove_width), never a small open. X chosen on
  dev. Everything else is L1.1.
- F2: small blind first in with only the big blind left (complete / all in / fold), after F1.
- O2 (opponent-model input) stays in the self-play thread, unbundled. Sizing, MC precision: later, separate.
