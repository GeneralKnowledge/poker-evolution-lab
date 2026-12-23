# C3: stack-aware response to a pre-flop shove, dev results (seed 70 grid, seed 71 SNG screen)

Candidate `e1b_hu_sc` (poker/agents/l1_shovecall.py): only the spot "facing a single pre-flop all-in, nobody
else in voluntarily" changes. Shover's range = push/fold width for the shover's stack and position (population
prior, no reads); decision by tournament (ICM) equity with 1,000 equity samples; chip EV recorded beside it.
Not a hard-coded call: the same rule folds 77 to a 40 bb shove and calls it against a 6 bb shove.

## Situation grid (research/stack_suite.py --grid shove, seed 70)
720 situations: hands 22/55/77/99/A5o/KTs x shover 3/6/10/15 bb x five shover/hero position pairs (CO or BTN
shoving into SB or BB; SB shoving into BB) x shover range tight/standard/wide (0.6x/1.0x/1.6x the push/fold
width) x six left / bubble; ante 1/8 bb; hero 25 bb; 400 rollouts per root action; value = end-of-hand ICM and
chips.

| Slice | Reference regret (ICM buy-ins / chips bb) | C3 regret | Clear mistakes ref / C3 |
|---|---|---|---|
| all 720 | 0.0199 / 0.91 | 0.0128 / 0.56 | 164 / 71 |
| shover 3 bb | 0.0129 / 0.40 | 0.0060 / 0.18 | 43 / 8 |
| shover 6 bb | 0.0267 / 0.92 | 0.0151 / 0.51 | 66 / 29 |
| shover 10 bb | 0.0243 / 1.13 | 0.0180 / 0.69 | 40 / 24 |
| shover 15 bb | 0.0157 / 1.19 | 0.0122 / 0.87 | 15 / 10 |
| tight shovers (0.6x) | 0.0117 / 0.51 | 0.0117 / 0.34 | 32 / 20 |
| standard (1.0x) | 0.0195 / 0.92 | 0.0107 / 0.53 | 56 / 21 |
| wide (1.6x) | 0.0285 / 1.30 | 0.0161 / 0.82 | 76 / 30 |
| bubble | 0.0223 / 0.88 | 0.0122 / 0.49 | 89 / 32 |
| hero in SB | 0.0219 / 1.05 | 0.0099 / 0.43 | 88 / 16 |
| hero in BB | 0.0185 / 0.82 | 0.0148 / 0.66 | 76 / 55 |
| 77 | 0.0268 / 1.20 | 0.0179 / 0.72 | 35 / 20 |

C3 is better or equal in every slice, in ICM and in chips. Remaining regret is largest against wide shovers and
from the big blind at 6-10 bb: it assumes population-width shovers, so it under-calls players who shove wider
(that is where reads would help). The ICM-best and chip-best actions differ in 110 of 720 situations; C3
decides on ICM. Limitation: from the small blind it ignores the big blind still to act behind.

## Dev SNG screen (Level 1 fields, 100 blocks, seed 71, candidate mode)
Pooled payout +0.002 [-0.005, +0.009] buy-ins; chips +0.16 [-0.00, +0.32] bb per SNG; every field
non-inferior; probes no worse than the reference (P1/P3 fail for both, inherited). Seven slices flagged, five in
weak_lag (100 blocks; slices are powered only at 600). The spot is rare in these fields, so the per-SNG effect
is small: a clear situational improvement with no measurable tournament gain yet at this size.
