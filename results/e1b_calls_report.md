# E1-B post-flop calling diagnostic: result (confirm seeds 475-478)

Prereg `experiments/e1b_calls_prereg.md` (frozen 87936ec before these seeds). 4 seeds x 400 decks x 6
rotations per table and arm, paired vs frozen E1-A, all-in-adjusted bb/100. Data `results/e1b_confirm.json`.

| Arm | competent (styles + 5xE1-A) | weak (soft + adv + mixed) | Holm table losses | verdict |
|---|---|---|---|---|
| **C** `e1b:conf,0.4` | **+23.1 [+7.0, +39.2]** | **+0.8 [-2.4, +4.0]** | none (styles +33.9 gain) | **CONFIRMED** |
| U `e1b:uniform,0.4` | +20.4 [+2.6, +38.3] | -76.8 [-99.3, -54.3] | soft -124, adversarial -69 | tighter everywhere |

Per table, C: soft +0.2, styles +33.9 [+11.6, +56.1], adversarial +3.9, 5xE1-A +12.3 [-11.0, +35.5], mixed -1.7.
E1-A's fold-to-bet at the competent tables goes 0.40-0.46 -> 0.66-0.75 with C; unchanged elsewhere
(U pushes it to 0.79-0.88 everywhere).

## Reading
The confidence-aware threshold removes part of the competent-table leak and keeps E1-A's weak-table
edge; the uniform version buys the same competent gain at a large weak-table cost. So the leak is
opponent-specific, and E1-A's own opponent model is enough to target it.

## Caveats
- The confirmed gain (+23) is well below the screening estimate (+60 on monitor 4510/4511): selection
  of delta on the screen inflated it; +23 is the honest number.
- C keys on a bettor rarely going to showdown. A player who shows down rarely but bluffs a lot could
  exploit it; not tested (the styles table includes a bluffer, which did not punish it). An ABR-style
  attack on C is the natural robustness check.
- Chip EV in 100 bb cash only; SNG value not measured.
- E1-A is unchanged; C is a separate agent (`poker/agents/e1b.py`).
