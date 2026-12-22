# Self-play report: population `competent_lunatic` (evaluation)

four competent opponents and one lunatic (1.5-2x pot with any hand).  Seed 300 (dev), 15 blocks x 6 seat rotations = 90 tournaments, preset `standard`, 64 hands per tournament. Logging-only check: 15 tournaments replayed without receipts, identical.

Seat rotation: every slot plays every seat on the same cards within a block; intervals are over blocks.

## Results by slot

| slot | agent | role | buy-ins won (return) | 95% CI | 1st | ITM | chips bb/100 | all-in adj bb/100 |
|---|---|---|---|---|---|---|---|---|
| 0 | `e1b_hu_sc` | reference | 1.353 | [1.106, 1.600] | 24.4% | 64.4% | +19.2 | +10.7 |
| 1 | `style:tight` | style:tight | 0.827 | [0.627, 1.027] | 7.8% | 46.7% | -25.9 | -27.0 |
| 2 | `style:positional` | style:positional | 0.960 | [0.755, 1.165] | 20.0% | 45.6% | +20.2 | +24.6 |
| 3 | `style:adaptive` | style:adaptive | 0.973 | [0.803, 1.144] | 13.3% | 51.1% | -8.6 | +0.8 |
| 4 | `icm0` | icm0 | 1.300 | [1.059, 1.541] | 25.6% | 61.1% | +8.8 | +0.8 |
| 5 | `scn:overbettor` | scn:overbettor | 0.587 | [0.449, 0.724] | 8.9% | 31.1% | -76.6 | -53.2 |

## Slot 0 (`e1b_hu_sc`) in detail

### By tournament stage

| stage | hands | chips bb/100 | ICM equity per tournament (buy-ins) |
|---|---|---|---|
| early | 1779 | +12.8 | +0.097 [-0.003, +0.196] |
| middle | 121 | -10.0 | +0.007 [-0.039, +0.054] |
| late | 1323 | +32.4 | +0.220 [+0.040, +0.400] |
| heads_up | 735 | +18.3 | +0.029 [-0.044, +0.103] |

### By position (chips)

| position | hands | bb/100 |
|---|---|---|
| UTG | 187 | +76.5 |
| HJ | 347 | -15.8 |
| CO | 519 | +49.0 |
| BTN | 728 | +81.9 |
| SB | 725 | -31.3 |
| BB | 717 | -9.4 |
| HU_BTN | 372 | +51.9 |
| HU_BB | 363 | -16.1 |

### By opponent (net chips won from each, bb per tournament)

| opponent | mean | 95% CI |
|---|---|---|
| `icm0` | -1.62 | [-8.13, +4.89] |
| `scn:overbettor` | +6.88 | [+1.83, +11.92] |
| `style:adaptive` | +3.86 | [-1.48, +9.21] |
| `style:positional` | +0.42 | [-5.33, +6.18] |
| `style:tight` | -0.89 | [-4.72, +2.94] |

### All-in calls: 172 calls, true equity against the cards actually held 0.477 vs price 0.194; flagged by allin_call_weak: 2

### Prediction calibration (stated equity vs true equity at all-in calls, n=171, MSE 0.1013)

| stated | n | mean stated | mean true |
|---|---|---|---|
| 0.1 | 2 | 0.153 | 0.083 |
| 0.2 | 20 | 0.259 | 0.334 |
| 0.3 | 36 | 0.347 | 0.407 |
| 0.4 | 29 | 0.449 | 0.373 |
| 0.5 | 22 | 0.545 | 0.333 |
| 0.6 | 24 | 0.652 | 0.626 |
| 0.7 | 15 | 0.739 | 0.597 |
| 0.8 | 10 | 0.843 | 0.613 |
| 0.9 | 13 | 0.940 | 0.894 |

## Pathology leads (52 over 30897 decisions)

_every flag is an investigation lead, not a proven mistake._ Open any decision lead in the viewer by its tournament (t, rotation) and hand.

| agent | detector | leads |
|---|---|---|
| `icm0` | allin_call_weak | 2 |
| `icm0` | open_then_fold_short | 2 |
| `icm0` | overfold_strong | 1 |
| `icm0` | size_tell | 1 |
| `e1b_hu_sc` | open_then_fold_short | 8 |
| `e1b_hu_sc` | allin_call_weak | 2 |
| `e1b_hu_sc` | size_tell | 2 |
| `e1b_hu_sc` | ignores_evidence | 1 |
| `scn:overbettor` | allin_call_weak | 3 |
| `scn:overbettor` | open_then_fold_short | 3 |
| `scn:overbettor` | overfold_strong | 1 |
| `scn:overbettor` | ignores_evidence | 1 |
| `style:positional` | open_then_fold_short | 8 |
| `style:positional` | allin_call_weak | 1 |
| `style:positional` | size_tell | 1 |
| `style:adaptive` | allin_call_weak | 3 |
| `style:adaptive` | open_then_fold_short | 1 |
| `style:adaptive` | ignores_evidence | 1 |
| `style:adaptive` | size_tell | 1 |
| `style:adaptive` | wrong_target | 1 |
| `style:tight` | allin_call_weak | 3 |
| `style:tight` | open_then_fold_short | 2 |
| `style:tight` | size_tell | 2 |
| `style:tight` | wrong_target | 1 |

### Top leads

- **overfold_strong** `icm0`: folded a set or two pair (both hole cards) facing a bet at a 29% price (computational; t=1 rot=0 hand 3)
- **allin_call_weak** `e1b_hu_sc`: called an all-in with high card at a 31% price (observational; t=8 rot=2 hand 12)
- **allin_call_weak** `e1b_hu_sc`: called an all-in with high card at a 35% price (observational; t=6 rot=0 hand 31)
- **allin_call_weak** `scn:overbettor`: called an all-in with high card at a 35% price (observational; t=12 rot=2 hand 25)
- **overfold_strong** `scn:overbettor`: folded AKo (top 3%) to one raise at a 24% price (computational; t=11 rot=5 hand 9)
- **allin_call_weak** `icm0`: called an all-in with high card at a 39% price (observational; t=13 rot=1 hand 16)
- **allin_call_weak** `style:positional`: called an all-in with high card at a 33% price (observational; t=10 rot=1 hand 25)
- **allin_call_weak** `style:adaptive`: called an all-in with high card at a 39% price (computational; t=9 rot=3 hand 12)
- **allin_call_weak** `style:tight`: called an all-in with high card at a 33% price (observational; t=12 rot=0 hand 25)
- **allin_call_weak** `style:tight`: called an all-in with high card at a 32% price (observational; t=2 rot=5 hand 51)
- **allin_call_weak** `icm0`: called an all-in with high card at a 32% price (observational; t=12 rot=1 hand 25)
- **open_then_fold_short** `icm0`: raised at 14.8 bb, then folded with 20% of its stack in (strategic; t=6 rot=1 hand 31)
- **open_then_fold_short** `icm0`: raised at 13.1 bb, then folded with 23% of its stack in (strategic; t=13 rot=3 hand 26)
- **open_then_fold_short** `e1b_hu_sc`: raised at 10.8 bb, then folded with 28% of its stack in (strategic; t=14 rot=4 hand 37)
- **open_then_fold_short** `e1b_hu_sc`: raised at 11.4 bb, then folded with 23% of its stack in (strategic; t=3 rot=3 hand 59)
- **open_then_fold_short** `e1b_hu_sc`: raised at 13.0 bb, then folded with 20% of its stack in (strategic; t=6 rot=4 hand 71)
- **open_then_fold_short** `scn:overbettor`: raised at 12.4 bb, then folded with 21% of its stack in (strategic; t=10 rot=5 hand 72)
- **open_then_fold_short** `style:tight`: raised at 10.2 bb, then folded with 26% of its stack in (strategic; t=11 rot=5 hand 50)
- **open_then_fold_short** `style:positional`: raised at 9.2 bb, then folded with 28% of its stack in (strategic; t=11 rot=5 hand 54)
- **open_then_fold_short** `e1b_hu_sc`: raised at 12.3 bb, then folded with 21% of its stack in (strategic; t=13 rot=0 hand 70)
- **open_then_fold_short** `e1b_hu_sc`: raised at 9.4 bb, then folded with 28% of its stack in (strategic; t=2 rot=5 hand 45)
- **open_then_fold_short** `style:positional`: raised at 7.2 bb, then folded with 36% of its stack in (strategic; t=4 rot=4 hand 42)
- **open_then_fold_short** `style:positional`: raised at 11.5 bb, then folded with 23% of its stack in (strategic; t=5 rot=1 hand 41)
- **open_then_fold_short** `style:positional`: raised at 10.6 bb, then folded with 24% of its stack in (strategic; t=5 rot=1 hand 45)
- **open_then_fold_short** `style:positional`: raised at 11.0 bb, then folded with 24% of its stack in (strategic; t=7 rot=4 hand 40)
