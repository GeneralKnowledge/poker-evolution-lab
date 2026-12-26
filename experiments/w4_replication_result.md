# W4 replication on seed 9970: result (prereg experiments/w4_replication_prereg.md, frozen 63d77f6)

Run 23:05-00:56 UTC, 50 blocks x 6 rotations x 10 fields per arm, nothing changed after freezing (the fair oracle
class is byte-identical to f29da9c; the population class was appended to the same file afterwards and does not
touch it). Leak test passed on the frozen commit. Reports: `results/w4/replication_9970.json`
(`research/w4_ladder_report.py`), `results/w4/fair_logs_9970.json` (`research/w4_fair_logs.py`).

## Whole tournaments, payout per SNG minus L1.1 (board+deal AIVAT; raw and chips beside)

| Arm (decides at "facing a post-flop bet") | 9970 | raw | chips bb | dev 382 |
|---|---|---|---|---|
| T1-icm response policy (swap) | +0.147 [+0.109, +0.185] | +0.158 | +2.1 (n.s.) | +0.094 |
| **Fair oracle (exact programs, hidden cards)** | **+0.288 [+0.258, +0.319]** | +0.320 | +16.8 [+14.5, +19.1] | +0.246 |
| Card-revealing oracle | +0.572 [+0.533, +0.611] | +0.580 | +32.4 | +0.512 |

Fair oracle per field: competent +0.49, beginner +0.38, passive +0.31, deceptive +0.29, fit-fold +0.26, mixed
+0.23, station +0.21, soft +0.20, LAG +0.14, T1 table +0.07.

## Pre-set readings

| | Rule | 9970 | Holds |
|---|---|---|---|
| R1 | fair - L1.1 lower bound > 0 and point >= +0.12 | +0.288, LB +0.258 | yes |
| R2 | > 0 in >= 8 of 10 fields | 10 of 10 | yes |
| R3 | card - fair lower bound > 0 | +0.283 [+0.249, +0.317] | yes |
| R4 | share of the card ceiling recovered | **0.50 [0.46, 0.55]** (dev 0.48) | reported |
| R5 bias | station / passive / fit-fold: L1.1 bias > +0.08, fair abs bias < 0.04 | L1.1 +0.144 / +0.145 / +0.112; fair +0.027 / +0.025 / +0.010 | yes |
| R5 uncertainty | competent / t1: L1.1 abs bias < 0.04, fair cuts error by >= 0.05 | bias +0.024 / +0.023; error 0.208 -> 0.128, 0.222 -> 0.117 | yes |
| R5 hard to read | soft / competent / LAG: bits on the true hand < 1.0 | 0.63 / 0.72 / 0.79 | yes |

Share of the card ceiling by field group: uncertainty fields 0.71 [0.58, 0.85], bias fields 0.51 [0.41, 0.61],
hard-to-read 0.44 [0.37, 0.52]. The swap recovers 0.26 of the ceiling overall and only 0.07 in the bias fields.

Note: on the T1 table the card oracle gains only +0.04 on 9970 (dev 382: +0.25), and the fair oracle +0.07; the T1
table is the noisiest field for these arms and should not be read alone.

**W4 replicates.** Knowing the opponents' exact programs, without their cards, recovers about half of the
card-reveal ceiling, in every field, with chips, and the three failure types hold on a fresh seed.
