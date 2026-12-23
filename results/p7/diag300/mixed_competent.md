# Self-play report: population `mixed_competent` (evaluation)

mixed competent opponents (different styles, all read opponents).  Seed 300 (dev), 15 blocks x 6 seat rotations = 90 tournaments, preset `standard`, 68 hands per tournament. Logging-only check: 15 tournaments replayed without receipts, identical.

Seat rotation: every slot plays every seat on the same cards within a block; intervals are over blocks.

## Results by slot

| slot | agent | role | buy-ins won (return) | 95% CI | 1st | ITM | chips bb/100 | all-in adj bb/100 |
|---|---|---|---|---|---|---|---|---|
| 0 | `e1b_hu_sc` | reference | 1.273 | [1.027, 1.519] | 30.0% | 54.4% | +15.4 | +10.7 |
| 1 | `style:tight` | style:tight | 1.187 | [0.957, 1.416] | 16.7% | 62.2% | -9.1 | -10.8 |
| 2 | `style:aggressive` | style:aggressive | 0.780 | [0.551, 1.009] | 12.2% | 38.9% | -11.8 | -12.0 |
| 3 | `style:positional` | style:positional | 0.773 | [0.561, 0.986] | 10.0% | 42.2% | -34.1 | -32.2 |
| 4 | `style:adaptive` | style:adaptive | 0.873 | [0.652, 1.095] | 11.1% | 48.9% | -26.0 | -29.1 |
| 5 | `icm0` | icm0 | 1.113 | [0.834, 1.392] | 20.0% | 53.3% | -0.6 | +25.7 |

## Slot 0 (`e1b_hu_sc`) in detail

### By tournament stage

| stage | hands | chips bb/100 | ICM equity per tournament (buy-ins) |
|---|---|---|---|
| early | 1779 | -0.4 | +0.013 [-0.108, +0.134] |
| middle | 97 | +45.1 | +0.025 [-0.044, +0.095] |
| late | 1168 | +42.6 | +0.146 [+0.039, +0.252] |
| heads_up | 762 | +28.7 | +0.090 [-0.000, +0.179] |

### By position (chips)

| position | hands | bb/100 |
|---|---|---|
| UTG | 174 | +74.6 |
| HJ | 341 | -25.9 |
| CO | 523 | +33.6 |
| BTN | 666 | +47.1 |
| SB | 667 | -39.8 |
| BB | 673 | +39.9 |
| HU_BTN | 388 | +18.3 |
| HU_BB | 374 | +39.5 |

### By opponent (net chips won from each, bb per tournament)

| opponent | mean | 95% CI |
|---|---|---|
| `icm0` | +5.29 | [+0.41, +10.16] |
| `style:adaptive` | +0.18 | [-5.47, +5.83] |
| `style:aggressive` | +1.79 | [-4.75, +8.33] |
| `style:positional` | +5.37 | [+0.15, +10.59] |
| `style:tight` | -4.26 | [-9.58, +1.05] |

### All-in calls: 142 calls, true equity against the cards actually held 0.431 vs price 0.213; flagged by allin_call_weak: 0

### Prediction calibration (stated equity vs true equity at all-in calls, n=140, MSE 0.1062)

| stated | n | mean stated | mean true |
|---|---|---|---|
| 0.1 | 1 | 0.162 | 0.311 |
| 0.2 | 9 | 0.260 | 0.382 |
| 0.3 | 27 | 0.344 | 0.357 |
| 0.4 | 20 | 0.455 | 0.380 |
| 0.5 | 37 | 0.547 | 0.347 |
| 0.6 | 16 | 0.634 | 0.430 |
| 0.7 | 13 | 0.744 | 0.487 |
| 0.8 | 9 | 0.847 | 0.599 |
| 0.9 | 8 | 0.966 | 0.937 |

## Pathology leads (41 over 33218 decisions)

_every flag is an investigation lead, not a proven mistake._ Open any decision lead in the viewer by its tournament (t, rotation) and hand.

| agent | detector | leads |
|---|---|---|
| `style:tight` | open_then_fold_short | 2 |
| `style:tight` | size_tell | 2 |
| `style:tight` | overfold_strong | 1 |
| `style:tight` | wrong_target | 1 |
| `style:positional` | open_then_fold_short | 4 |
| `style:positional` | allin_call_weak | 1 |
| `style:positional` | size_tell | 1 |
| `style:adaptive` | allin_call_weak | 4 |
| `style:adaptive` | open_then_fold_short | 3 |
| `style:adaptive` | size_tell | 1 |
| `style:aggressive` | open_then_fold_short | 6 |
| `style:aggressive` | allin_call_weak | 2 |
| `style:aggressive` | size_tell | 1 |
| `style:aggressive` | wrong_target | 1 |
| `e1b_hu_sc` | open_then_fold_short | 7 |
| `e1b_hu_sc` | size_tell | 1 |
| `e1b_hu_sc` | wrong_target | 1 |
| `icm0` | size_tell | 1 |
| `icm0` | contradiction | 1 |

### Top leads

- **overfold_strong** `style:tight`: folded a set or two pair (both hole cards) facing a bet at a 34% price (computational; t=1 rot=3 hand 3)
- **allin_call_weak** `style:positional`: called an all-in with high card at a 30% price (observational; t=6 rot=0 hand 8)
- **allin_call_weak** `style:adaptive`: called an all-in with high card at a 33% price (observational; t=14 rot=4 hand 11)
- **allin_call_weak** `style:adaptive`: called an all-in with high card at a 34% price (computational; t=8 rot=3 hand 23)
- **open_then_fold_short** `style:aggressive`: raised at 14.4 bb, then folded with 22% of its stack in (strategic; t=7 rot=4 hand 56)
- **open_then_fold_short** `e1b_hu_sc`: raised at 11.8 bb, then folded with 22% of its stack in (strategic; t=3 rot=1 hand 79)
- **open_then_fold_short** `style:aggressive`: raised at 12.3 bb, then folded with 21% of its stack in (strategic; t=3 rot=2 hand 50)
- **open_then_fold_short** `style:adaptive`: raised at 12.0 bb, then folded with 22% of its stack in (strategic; t=7 rot=5 hand 54)
- **open_then_fold_short** `e1b_hu_sc`: raised at 10.9 bb, then folded with 24% of its stack in (strategic; t=8 rot=5 hand 73)
- **open_then_fold_short** `e1b_hu_sc`: raised at 12.8 bb, then folded with 20% of its stack in (strategic; t=10 rot=3 hand 70)
- **open_then_fold_short** `e1b_hu_sc`: raised at 10.8 bb, then folded with 24% of its stack in (strategic; t=10 rot=3 hand 72)
- **open_then_fold_short** `e1b_hu_sc`: raised at 10.6 bb, then folded with 25% of its stack in (strategic; t=1 rot=2 hand 46)
- **open_then_fold_short** `style:tight`: raised at 8.3 bb, then folded with 31% of its stack in (strategic; t=5 rot=2 hand 41)
- **open_then_fold_short** `style:aggressive`: raised at 7.7 bb, then folded with 34% of its stack in (strategic; t=6 rot=5 hand 46)
- **open_then_fold_short** `style:adaptive`: raised at 9.2 bb, then folded with 28% of its stack in (strategic; t=7 rot=4 hand 46)
- **open_then_fold_short** `style:positional`: raised at 11.6 bb, then folded with 23% of its stack in (strategic; t=8 rot=1 hand 44)
- **open_then_fold_short** `style:positional`: raised at 7.2 bb, then folded with 36% of its stack in (strategic; t=8 rot=1 hand 47)
- **open_then_fold_short** `style:positional`: raised at 6.4 bb, then folded with 41% of its stack in (strategic; t=11 rot=5 hand 40)
- **open_then_fold_short** `style:adaptive`: raised at 11.8 bb, then folded with 22% of its stack in (strategic; t=12 rot=0 hand 47)
- **open_then_fold_short** `style:tight`: raised at 10.0 bb, then folded with 26% of its stack in (strategic; t=13 rot=1 hand 41)
- **open_then_fold_short** `e1b_hu_sc`: raised at 11.6 bb, then folded with 22% of its stack in (strategic; t=5 rot=3 hand 66)
- **open_then_fold_short** `style:positional`: raised at 10.1 bb, then folded with 26% of its stack in (strategic; t=8 rot=1 hand 61)
- **open_then_fold_short** `style:aggressive`: raised at 9.1 bb, then folded with 28% of its stack in (strategic; t=0 rot=3 hand 37)
- **open_then_fold_short** `style:aggressive`: raised at 9.0 bb, then folded with 28% of its stack in (strategic; t=10 rot=3 hand 9)
- **open_then_fold_short** `e1b_hu_sc`: raised at 10.7 bb, then folded with 23% of its stack in (strategic; t=12 rot=1 hand 30)
