# R1 diagnosis: why extra training lost held-out strength

Exploratory, dev seeds 420/421 only (`research/r1_diagnose.py`, `results/r1_diagnose.json`). No held-out seed or
opponent was used beyond the frozen R1 evaluation; the R1 verdict (both arms not demonstrated) stands unchanged.

## Findings

1. **Training reward kept rising.** R1-A's in-training result climbed from about 600 to 740 bb/100 over 2000
   iterations (R1-C 364 to 560, then 480). The learner kept getting better against its own training opponents.

2. **Every dev table says R1 improved.** Paired vs s48 at iteration 2000 (bb/100, mean of 2 seeds, 400 decks each):

   | Arm | soft | styles | aggro (dev) | 5xE1-A | 5xs48 |
   |---|---|---|---|---|---|
   | R1-A | +488 | +92 | +238 | +81 | +25 |
   | R1-C | +446 | -25 | +225 | +32 | +22 |

   The held-out board said the opposite: R1-A -69, R1-C -218 vs s48. All five dev tables are built from opponents
   that are in the training mix (fixtures, styles, E1-A, s48), so they measure in-distribution play. **No dev table
   predicted the held-out loss**, so neither checkpoint selection nor early stopping could have caught it.

3. **The losses are specific to H1 and H3.** Per held-out table (R1-A / R1-C vs s48): H1 -206 / -409, H2 +345 /
   +201, H3 -347 / -445. H1 and H3 share two opponent types that H2 lacks: the maniac and the trapper. Neither type
   has a close analogue in training. This is an inference from table composition, not a measured cause; testing
   it directly on held-out opponents would spend the held-out set, so we don't.

4. **Not passivity.** Both arms play looser than s48 (VPIP about 0.73-0.88 vs 0.56-0.62), with similar PFR and lower
   fold-to-bet. A looser, stickier policy profits from the training population and is plausibly punished by
   re-raising maniacs and slow-playing trappers.

## Interpretation (as recorded with the user, 2026-12-20 09:48Z)

| Finding | Interpretation |
|---|---|
| R1-A and R1-C beat s48 on the training-mix dev tables | Training improves play against represented opponents |
| No dev table predicted the held-out losses | The validation population was inadequate |
| H1/H3 contain maniac/trapper types absent from training | Plausible explanation (hypothesis, not demonstrated) |
| R1 had no independent validation population | Experimental design deficiency |
| R1-C | Kept as a specialist |

Held-out seeds are not reopened to test the hypothesis.

## What this means

R1's failure is a generalisation failure of the training population, not of the robustness method: more training
on the same opponents makes the policy better at them and worse at styles it never saw. R1-C's exploitability gain
(-162 bb/100) is real but bought on the same narrow population.

## What a fixed R1 would change (not run; would need a new pre-registration)

- **A validation population**, separate from training and from held-out: styles absent from training, designed
  from general poker concepts (not from the held-out code), used for checkpoint selection and early stopping. The
  charter already calls for a separate dev validation set; R1 did not have one.
- **A wider training population**: PET v1's personalities (Trapper, Gambler, Predator, Chameleon) give the learner
  the opponent types the held-out losses point to.
- **Shorter runs with selection on validation**: s48 itself trained for only 290 iterations; R1 ran 2000.
- Keep R1-C as a preserved specialist (`training/checkpoints/r1_C_it2000.npz`): +61 vs E1-A and the router on
  held-out, and much less exploitable than s48, but not a replacement for it.
