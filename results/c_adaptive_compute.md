# Experiment C (= spec D1): adaptive computation at equal measured CPU (EXPLORATORY, monitor seeds 4200-4202)

Arms (poker/agents/thinking.py; E1-A frozen, `thinking:full` verified block-identical to E1-A):
lite (no opponent stats, exploit 0, equity vs random hands) -> stats (+ opponent statistics) -> full (+ range
equity = E1-A, 150 samples) -> adaptive (full, but 50 samples first and a top-up to n1 when the estimate is within
2 standard errors of a decision threshold). n0 = 50 and delta = 2 fixed in advance; n1 = 200 chosen on seed 4200 as
the value whose mean CPU per decision is closest to full.

## Compute (seed 4201, 200 decks x 6 rotations per table)
| arm | CPU ms / decision | samples / decision | equity calls in thinking mode |
|---|---|---|---|
| lite | 0.74 | 113 | - |
| stats | 0.70 | 113 | - |
| full | 0.73 | 109 | - |
| adaptive | 0.62 | 90 | 49% |

## Play (paired bb/100, 1000 decks x 6 rotations, seeds 4201/4202)
| comparison | soft | styles | adversarial | 5xE1-A | pooled |
|---|---|---|---|---|---|
| adaptive - full (core test) | +0.8 | +1.6 | -2.5 | +8.9 | **+2.2 [-9.7, +14.0]** |
| stats - lite | +91.1 | -5.3 | +99.6 | -2.5 | +45.8 [+31.9, +59.6] |
| full - stats | -103.4 | +249.0 | -20.5 | +238.0 | +90.8 [+67.9, +113.7] |
| full - lite | -12.2 | +243.7 | +79.1 | +235.5 | +136.5 [+114.2, +158.8] |

## Reading
- Core test: **adaptive computation gives no measurable gain** at equal (here 15% lower) CPU. Not demonstrated.
- E1-A's compute is not its bottleneck: under 1 ms per decision, and spending it more cleverly changes nothing.
  What it computes with matters: opponent statistics +46, range equity +91 (but -103 on soft tables, the same
  over-estimation PR 9/11 found). Better beliefs, not more samples, is the lever.
- The trigger is not selective (49% of equity calls enter thinking mode): a +-2 SE band at 50 samples is wide.
- Not done: the full compute report (by street, pot size, opponent type, uncertainty, action-value gap) and an
  action-analyser tool. Given this null, more samples or rollouts on E1-A's current beliefs are unlikely to pay.

Reproduce: `research/c_adaptive_compute.py calib`, then `match results/c_match.json`.
