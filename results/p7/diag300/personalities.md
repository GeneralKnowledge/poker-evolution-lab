# Self-play report: population `personalities` (evaluation)

personalities A-D and F around the candidate (E = icm0 is in mixed_competent).  Seed 300 (dev), 15 blocks x 6 seat rotations = 90 tournaments, preset `standard`, 71 hands per tournament. Logging-only check: 15 tournaments replayed without receipts, identical.

Seat rotation: every slot plays every seat on the same cards within a block; intervals are over blocks.

## Results by slot

| slot | agent | role | buy-ins won (return) | 95% CI | 1st | ITM | chips bb/100 | all-in adj bb/100 |
|---|---|---|---|---|---|---|---|---|
| 0 | `e1b_hu_sc` | reference | 1.160 | [1.003, 1.317] | 20.0% | 57.8% | -9.7 | -3.3 |
| 1 | `persona:A` | persona:A | 1.013 | [0.745, 1.282] | 15.6% | 51.1% | -21.7 | -22.4 |
| 2 | `persona:B` | persona:B | 1.160 | [0.814, 1.506] | 23.3% | 54.4% | +17.1 | +11.1 |
| 3 | `persona:C` | persona:C | 0.773 | [0.558, 0.988] | 13.3% | 37.8% | -20.5 | -17.1 |
| 4 | `persona:D` | persona:D | 0.927 | [0.787, 1.067] | 15.6% | 46.7% | +2.4 | +3.5 |
| 5 | `persona:F` | persona:F | 0.967 | [0.743, 1.190] | 12.2% | 52.2% | -13.3 | -3.5 |

## Slot 0 (`e1b_hu_sc`) in detail

### By tournament stage

| stage | hands | chips bb/100 | ICM equity per tournament (buy-ins) |
|---|---|---|---|
| early | 1911 | -8.8 | +0.010 [-0.093, +0.114] |
| middle | 181 | -10.8 | -0.000 [-0.069, +0.068] |
| late | 1016 | +7.7 | +0.137 [+0.010, +0.265] |
| heads_up | 589 | -13.3 | +0.013 [-0.066, +0.092] |

### By position (chips)

| position | hands | bb/100 |
|---|---|---|
| UTG | 197 | +76.6 |
| HJ | 382 | -29.1 |
| CO | 516 | +50.5 |
| BTN | 671 | +47.1 |
| SB | 675 | -49.4 |
| BB | 667 | -58.8 |
| HU_BTN | 300 | -24.8 |
| HU_BB | 289 | -1.4 |

### By opponent (net chips won from each, bb per tournament)

| opponent | mean | 95% CI |
|---|---|---|
| `persona:A` | -2.88 | [-7.71, +1.95] |
| `persona:B` | -3.30 | [-9.82, +3.22] |
| `persona:C` | +1.43 | [-3.54, +6.39] |
| `persona:D` | -2.59 | [-7.85, +2.66] |
| `persona:F` | +5.27 | [+0.89, +9.65] |

### All-in calls: 133 calls, true equity against the cards actually held 0.373 vs price 0.194; flagged by allin_call_weak: 1

### Prediction calibration (stated equity vs true equity at all-in calls, n=132, MSE 0.0999)

| stated | n | mean stated | mean true |
|---|---|---|---|
| 0.1 | 4 | 0.161 | 0.125 |
| 0.2 | 9 | 0.264 | 0.279 |
| 0.3 | 26 | 0.352 | 0.236 |
| 0.4 | 18 | 0.446 | 0.156 |
| 0.5 | 26 | 0.550 | 0.279 |
| 0.6 | 13 | 0.639 | 0.537 |
| 0.7 | 13 | 0.761 | 0.493 |
| 0.8 | 13 | 0.849 | 0.593 |
| 0.9 | 10 | 0.948 | 0.909 |

## Behavioural adaptation (opponents with a recorded switch)

| agent | opponent | opp raise rate before -> after | agent fold rate vs it before -> after | n facing |
|---|---|---|---|---|
| `e1b_hu_sc` | `persona:F` | 15% -> 23% | 82% -> 76% | 163 / 235 |
| `persona:A` | `persona:F` | 15% -> 23% | 73% -> 74% | 155 / 208 |
| `persona:B` | `persona:F` | 15% -> 23% | 69% -> 58% | 168 / 223 |
| `persona:C` | `persona:F` | 15% -> 23% | 63% -> 50% | 120 / 161 |
| `persona:D` | `persona:F` | 15% -> 23% | 47% -> 43% | 78 / 197 |

## Pathology leads (39 over 34709 decisions)

_every flag is an investigation lead, not a proven mistake._ Open any decision lead in the viewer by its tournament (t, rotation) and hand.

| agent | detector | leads |
|---|---|---|
| `e1b_hu_sc` | open_then_fold_short | 2 |
| `e1b_hu_sc` | overfold_strong | 1 |
| `e1b_hu_sc` | allin_call_weak | 1 |
| `e1b_hu_sc` | ignores_evidence | 1 |
| `e1b_hu_sc` | size_tell | 1 |
| `persona:C` | allin_call_weak | 4 |
| `persona:C` | open_then_fold_short | 2 |
| `persona:C` | size_tell | 1 |
| `persona:A` | allin_call_weak | 1 |
| `persona:A` | size_tell | 1 |
| `persona:A` | wrong_target | 1 |
| `persona:A` | no_adaptation | 1 |
| `persona:F` | open_then_fold_short | 2 |
| `persona:F` | size_tell | 2 |
| `persona:F` | overfold_strong | 1 |
| `persona:B` | open_then_fold_short | 3 |
| `persona:B` | allin_call_weak | 3 |
| `persona:B` | size_tell | 1 |
| `persona:D` | open_then_fold_short | 6 |
| `persona:D` | allin_call_weak | 2 |
| `persona:D` | size_tell | 1 |
| `persona:D` | no_adaptation | 1 |

### Top leads

- **overfold_strong** `e1b_hu_sc`: folded a set or two pair (both hole cards) facing a bet at a 33% price (observational; t=14 rot=1 hand 16)
- **allin_call_weak** `persona:C`: called an all-in with high card at a 30% price (observational; t=9 rot=2 hand 25)
- **allin_call_weak** `persona:A`: called an all-in with high card at a 32% price (observational; t=9 rot=3 hand 36)
- **allin_call_weak** `e1b_hu_sc`: called an all-in with high card at a 35% price (observational; t=9 rot=5 hand 36)
- **overfold_strong** `persona:F`: folded A5s (top 9%) to one raise at a 20% price (observational; t=11 rot=4 hand 10)
- **open_then_fold_short** `persona:B`: raised at 13.0 bb, then folded with 24% of its stack in (strategic; t=5 rot=4 hand 41)
- **allin_call_weak** `persona:D`: called an all-in with high card at a 33% price (observational; t=11 rot=5 hand 31)
- **open_then_fold_short** `persona:D`: raised at 12.5 bb, then folded with 21% of its stack in (strategic; t=4 rot=3 hand 50)
- **open_then_fold_short** `persona:B`: raised at 7.7 bb, then folded with 34% of its stack in (strategic; t=7 rot=2 hand 54)
- **open_then_fold_short** `persona:B`: raised at 7.1 bb, then folded with 37% of its stack in (strategic; t=11 rot=4 hand 87)
- **open_then_fold_short** `persona:C`: raised at 12.1 bb, then folded with 22% of its stack in (strategic; t=0 rot=2 hand 45)
- **open_then_fold_short** `persona:C`: raised at 7.3 bb, then folded with 35% of its stack in (strategic; t=0 rot=3 hand 48)
- **open_then_fold_short** `persona:F`: raised at 9.2 bb, then folded with 28% of its stack in (strategic; t=1 rot=1 hand 49)
- **open_then_fold_short** `e1b_hu_sc`: raised at 8.6 bb, then folded with 30% of its stack in (strategic; t=12 rot=0 hand 49)
- **open_then_fold_short** `persona:D`: raised at 11.0 bb, then folded with 23% of its stack in (strategic; t=0 rot=0 hand 26)
- **open_then_fold_short** `persona:D`: raised at 8.7 bb, then folded with 29% of its stack in (strategic; t=0 rot=1 hand 37)
- **open_then_fold_short** `persona:D`: raised at 12.2 bb, then folded with 21% of its stack in (strategic; t=0 rot=2 hand 37)
- **open_then_fold_short** `e1b_hu_sc`: raised at 10.5 bb, then folded with 24% of its stack in (strategic; t=7 rot=1 hand 31)
- **open_then_fold_short** `persona:D`: raised at 10.5 bb, then folded with 24% of its stack in (strategic; t=14 rot=0 hand 20)
- **open_then_fold_short** `persona:F`: raised at 12.5 bb, then folded with 20% of its stack in (strategic; t=14 rot=3 hand 37)
- **open_then_fold_short** `persona:D`: raised at 12.4 bb, then folded with 20% of its stack in (strategic; t=14 rot=4 hand 20)
- **ignores_evidence** `e1b_hu_sc`: called persona:A's shove with T9s after it had shown 2 shoves, all top-15% (observational; t=4 rot=1 hand 61)
- **allin_call_weak** `persona:B`: called an all-in with high card at a 33% price (computational; t=3 rot=1 hand 49)
- **allin_call_weak** `persona:C`: called an all-in with high card at a 33% price (observational; t=8 rot=3 hand 37)
- **allin_call_weak** `persona:B`: called an all-in with high card at a 32% price (computational; t=7 rot=3 hand 59)
