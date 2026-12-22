# Self-play report: population `lab_default` (evaluation)

the user's seat table: four references, the candidate, one different archetype (F).  Seed 300 (dev), 15 blocks x 6 seat rotations = 90 tournaments, preset `standard`, 68 hands per tournament. Logging-only check: 15 tournaments replayed without receipts, identical.

Seat rotation: every slot plays every seat on the same cards within a block; intervals are over blocks.

## Results by slot

| slot | agent | role | buy-ins won (return) | 95% CI | 1st | ITM | chips bb/100 | all-in adj bb/100 |
|---|---|---|---|---|---|---|---|---|
| 0 | `e1b_hu_sc` | reference | 1.100 | [0.863, 1.337] | 17.8% | 55.6% | -6.2 | -5.4 |
| 1 | `e1b_hu_sc` | reference | 1.033 | [0.831, 1.235] | 18.9% | 48.9% | -11.0 | -8.0 |
| 2 | `e1b_hu_sc` | reference | 0.860 | [0.699, 1.021] | 11.1% | 46.7% | -0.5 | +0.5 |
| 3 | `e1b_hu_sc` | reference | 1.013 | [0.795, 1.232] | 17.8% | 50.0% | -2.5 | +7.8 |
| 4 | `e1b_hu_sc` | reference | 1.013 | [0.765, 1.262] | 21.1% | 47.8% | -6.1 | -6.3 |
| 5 | `persona:F` | persona:F | 0.980 | [0.849, 1.111] | 13.3% | 51.1% | -10.8 | -17.0 |

Pooled over slots with the same agent:

- `e1b_hu_sc` (slots [0, 1, 2, 3, 4]): 1.004 [0.978, 1.030]
- `persona:F` (slots [5]): 0.980 [0.849, 1.111]

## Slot 0 (`e1b_hu_sc`) in detail

### By tournament stage

| stage | hands | chips bb/100 | ICM equity per tournament (buy-ins) |
|---|---|---|---|
| early | 1851 | +4.9 | +0.025 [-0.081, +0.131] |
| middle | 256 | +4.2 | +0.020 [-0.039, +0.080] |
| late | 1150 | -7.4 | +0.045 [-0.126, +0.216] |
| heads_up | 719 | +9.0 | +0.010 [-0.070, +0.090] |

### By position (chips)

| position | hands | bb/100 |
|---|---|---|
| UTG | 191 | +8.5 |
| HJ | 386 | +49.3 |
| CO | 535 | +47.7 |
| BTN | 711 | +33.4 |
| SB | 722 | -15.2 |
| BB | 712 | -80.4 |
| HU_BTN | 365 | +23.1 |
| HU_BB | 354 | -5.5 |

### By opponent (net chips won from each, bb per tournament)

| opponent | mean | 95% CI |
|---|---|---|
| `e1b_hu_sc` | -4.85 | [-15.88, +6.17] |
| `persona:F` | +5.76 | [+1.26, +10.26] |

### All-in calls: 135 calls, true equity against the cards actually held 0.381 vs price 0.190; flagged by allin_call_weak: 1

### Prediction calibration (stated equity vs true equity at all-in calls, n=131, MSE 0.0939)

| stated | n | mean stated | mean true |
|---|---|---|---|
| 0.1 | 3 | 0.189 | 0.183 |
| 0.2 | 13 | 0.264 | 0.209 |
| 0.3 | 20 | 0.346 | 0.221 |
| 0.4 | 22 | 0.449 | 0.200 |
| 0.5 | 22 | 0.553 | 0.181 |
| 0.6 | 14 | 0.653 | 0.531 |
| 0.7 | 21 | 0.743 | 0.568 |
| 0.8 | 7 | 0.845 | 0.781 |
| 0.9 | 9 | 0.957 | 0.918 |

## Behavioural adaptation (opponents with a recorded switch)

| agent | opponent | opp raise rate before -> after | agent fold rate vs it before -> after | n facing |
|---|---|---|---|---|
| `e1b_hu_sc` | `persona:F` | 16% -> 25% | 68% -> 63% | 711 / 1378 |

## Pathology leads (70 over 36992 decisions)

_every flag is an investigation lead, not a proven mistake._ Open any decision lead in the viewer by its tournament (t, rotation) and hand.

| agent | detector | leads |
|---|---|---|
| `e1b_hu_sc` | contradiction | 32 |
| `e1b_hu_sc` | open_then_fold_short | 20 |
| `e1b_hu_sc` | allin_call_weak | 5 |
| `e1b_hu_sc` | overfold_strong | 4 |
| `e1b_hu_sc` | size_tell | 2 |
| `e1b_hu_sc` | no_adaptation | 1 |
| `persona:F` | open_then_fold_short | 3 |
| `persona:F` | size_tell | 2 |
| `persona:F` | allin_call_weak | 1 |

### Top leads

- **overfold_strong** `e1b_hu_sc`: folded a set or two pair (both hole cards) facing a bet at a 33% price (computational; t=1 rot=2 hand 3)
- **allin_call_weak** `e1b_hu_sc`: called an all-in with high card at a 31% price (observational; t=6 rot=2 hand 8)
- **allin_call_weak** `e1b_hu_sc`: called an all-in with high card at a 31% price (observational; t=6 rot=3 hand 8)
- **overfold_strong** `e1b_hu_sc`: folded a set or two pair (both hole cards) facing a bet at a 33% price (computational; t=9 rot=2 hand 56)
- **overfold_strong** `e1b_hu_sc`: folded 88 (top 3%) to one raise at a 29% price (observational; t=4 rot=2 hand 14)
- **overfold_strong** `e1b_hu_sc`: folded AQo (top 6%) to one raise at a 29% price (observational; t=4 rot=2 hand 13)
- **open_then_fold_short** `persona:F`: raised at 14.3 bb, then folded with 22% of its stack in (strategic; t=5 rot=3 hand 41)
- **open_then_fold_short** `e1b_hu_sc`: raised at 8.2 bb, then folded with 38% of its stack in (strategic; t=9 rot=2 hand 60)
- **open_then_fold_short** `e1b_hu_sc`: raised at 14.5 bb, then folded with 21% of its stack in (strategic; t=3 rot=5 hand 34)
- **allin_call_weak** `persona:F`: called an all-in with high card at a 34% price (observational; t=13 rot=5 hand 20)
- **open_then_fold_short** `e1b_hu_sc`: raised at 12.6 bb, then folded with 21% of its stack in (strategic; t=3 rot=3 hand 70)
- **open_then_fold_short** `persona:F`: raised at 9.4 bb, then folded with 28% of its stack in (strategic; t=5 rot=2 hand 59)
- **open_then_fold_short** `e1b_hu_sc`: raised at 10.8 bb, then folded with 24% of its stack in (strategic; t=8 rot=3 hand 75)
- **open_then_fold_short** `e1b_hu_sc`: raised at 8.7 bb, then folded with 30% of its stack in (strategic; t=10 rot=1 hand 50)
- **open_then_fold_short** `e1b_hu_sc`: raised at 10.9 bb, then folded with 24% of its stack in (strategic; t=10 rot=3 hand 57)
- **open_then_fold_short** `e1b_hu_sc`: raised at 12.6 bb, then folded with 21% of its stack in (strategic; t=11 rot=5 hand 75)
- **open_then_fold_short** `e1b_hu_sc`: raised at 11.1 bb, then folded with 23% of its stack in (strategic; t=6 rot=4 hand 48)
- **open_then_fold_short** `e1b_hu_sc`: raised at 9.0 bb, then folded with 29% of its stack in (strategic; t=10 rot=3 hand 47)
- **open_then_fold_short** `e1b_hu_sc`: raised at 10.3 bb, then folded with 25% of its stack in (strategic; t=12 rot=3 hand 49)
- **open_then_fold_short** `e1b_hu_sc`: raised at 12.2 bb, then folded with 21% of its stack in (strategic; t=13 rot=0 hand 48)
- **open_then_fold_short** `e1b_hu_sc`: raised at 8.0 bb, then folded with 33% of its stack in (strategic; t=13 rot=5 hand 42)
- **open_then_fold_short** `e1b_hu_sc`: raised at 9.4 bb, then folded with 28% of its stack in (strategic; t=13 rot=5 hand 48)
- **open_then_fold_short** `e1b_hu_sc`: raised at 12.7 bb, then folded with 20% of its stack in (strategic; t=8 rot=5 hand 63)
- **open_then_fold_short** `e1b_hu_sc`: raised at 7.0 bb, then folded with 36% of its stack in (strategic; t=0 rot=1 hand 37)
- **open_then_fold_short** `e1b_hu_sc`: raised at 10.8 bb, then folded with 23% of its stack in (strategic; t=0 rot=2 hand 37)
