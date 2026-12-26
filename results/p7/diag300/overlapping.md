# Self-play report: population `overlapping` (evaluation)

several overlapping behavioural traits per player (Human Behaviour Layer).  Seed 300 (dev), 15 blocks x 6 seat rotations = 90 tournaments, preset `standard`, 68 hands per tournament. Logging-only check: 15 tournaments replayed without receipts, identical.

Seat rotation: every slot plays every seat on the same cards within a block; intervals are over blocks.

## Results by slot

| slot | agent | role | buy-ins won (return) | 95% CI | 1st | ITM | chips bb/100 | all-in adj bb/100 |
|---|---|---|---|---|---|---|---|---|
| 0 | `e1b_hu_sc` | reference | 1.520 | [1.266, 1.774] | 34.4% | 65.6% | +32.7 | +24.0 |
| 1 | `arch:mixed_human` | arch:mixed_human | 0.840 | [0.650, 1.030] | 13.3% | 43.3% | -22.6 | -15.6 |
| 2 | `arch:impulsive_gambler` | arch:impulsive_gambler | 0.980 | [0.742, 1.218] | 16.7% | 50.0% | -11.9 | -4.2 |
| 3 | `arch:ace_believer` | arch:ace_believer | 0.980 | [0.829, 1.131] | 12.2% | 51.1% | -9.9 | -11.6 |
| 4 | `arch:trapper` | arch:trapper | 1.073 | [0.871, 1.275] | 14.4% | 56.7% | -3.5 | -4.2 |
| 5 | `arch:overconfident` | arch:overconfident | 0.607 | [0.451, 0.763] | 8.9% | 33.3% | -29.1 | -19.5 |

## Slot 0 (`e1b_hu_sc`) in detail

### By tournament stage

| stage | hands | chips bb/100 | ICM equity per tournament (buy-ins) |
|---|---|---|---|
| early | 1890 | +33.7 | +0.097 [-0.023, +0.218] |
| middle | 152 | +15.6 | +0.012 [-0.056, +0.079] |
| late | 1090 | +51.7 | +0.287 [+0.112, +0.461] |
| heads_up | 1055 | +26.2 | +0.124 [+0.025, +0.224] |

### By position (chips)

| position | hands | bb/100 |
|---|---|---|
| UTG | 204 | -70.3 |
| HJ | 365 | +68.8 |
| CO | 510 | +53.7 |
| BTN | 680 | +62.7 |
| SB | 691 | +12.7 |
| BB | 682 | +48.2 |
| HU_BTN | 535 | +16.1 |
| HU_BB | 520 | +36.7 |

### By opponent (net chips won from each, bb per tournament)

| opponent | mean | 95% CI |
|---|---|---|
| `arch:ace_believer` | +1.64 | [-3.17, +6.46] |
| `arch:impulsive_gambler` | +4.64 | [-1.59, +10.87] |
| `arch:mixed_human` | +0.72 | [-4.13, +5.58] |
| `arch:overconfident` | +9.47 | [+3.57, +15.37] |
| `arch:trapper` | +0.21 | [-5.49, +5.91] |

### All-in calls: 139 calls, true equity against the cards actually held 0.385 vs price 0.204; flagged by allin_call_weak: 1

### Prediction calibration (stated equity vs true equity at all-in calls, n=136, MSE 0.1125)

| stated | n | mean stated | mean true |
|---|---|---|---|
| 0.1 | 1 | 0.183 | 0.107 |
| 0.2 | 10 | 0.254 | 0.195 |
| 0.3 | 17 | 0.360 | 0.271 |
| 0.4 | 29 | 0.449 | 0.239 |
| 0.5 | 22 | 0.538 | 0.389 |
| 0.6 | 24 | 0.644 | 0.339 |
| 0.7 | 10 | 0.740 | 0.292 |
| 0.8 | 12 | 0.851 | 0.754 |
| 0.9 | 11 | 0.951 | 0.874 |

## Pathology leads (51 over 33341 decisions)

_every flag is an investigation lead, not a proven mistake._ Open any decision lead in the viewer by its tournament (t, rotation) and hand.

| agent | detector | leads |
|---|---|---|
| `arch:overconfident` | allin_call_weak | 3 |
| `arch:overconfident` | open_then_fold_short | 3 |
| `arch:overconfident` | overfold_strong | 2 |
| `arch:overconfident` | size_tell | 1 |
| `arch:overconfident` | wrong_target | 1 |
| `arch:overconfident` | contradiction | 1 |
| `arch:trapper` | overfold_strong | 4 |
| `arch:trapper` | allin_call_weak | 4 |
| `arch:trapper` | size_tell | 3 |
| `arch:trapper` | wrong_target | 1 |
| `arch:trapper` | contradiction | 1 |
| `arch:ace_believer` | size_tell | 2 |
| `arch:ace_believer` | overfold_strong | 1 |
| `arch:ace_believer` | wrong_target | 1 |
| `arch:mixed_human` | wrong_target | 3 |
| `arch:mixed_human` | overfold_strong | 1 |
| `arch:mixed_human` | allin_call_weak | 1 |
| `arch:mixed_human` | size_tell | 1 |
| `e1b_hu_sc` | open_then_fold_short | 8 |
| `e1b_hu_sc` | allin_call_weak | 1 |
| `e1b_hu_sc` | ignores_evidence | 1 |
| `e1b_hu_sc` | size_tell | 1 |
| `e1b_hu_sc` | wrong_target | 1 |
| `arch:impulsive_gambler` | allin_call_weak | 4 |
| `arch:impulsive_gambler` | size_tell | 1 |

### Top leads

- **overfold_strong** `arch:overconfident`: folded a set or two pair (both hole cards) facing a bet at a 33% price (observational; t=14 rot=2 hand 16)
- **overfold_strong** `arch:trapper`: folded a set or two pair (both hole cards) facing a bet at a 33% price (computational; t=1 rot=0 hand 3)
- **overfold_strong** `arch:ace_believer`: folded a set or two pair (both hole cards) facing a bet at a 33% price (computational; t=1 rot=1 hand 3)
- **overfold_strong** `arch:mixed_human`: folded a set or two pair (both hole cards) facing a bet at a 25% price (computational; t=11 rot=5 hand 19)
- **allin_call_weak** `arch:overconfident`: called an all-in with high card at a 37% price (computational; t=4 rot=1 hand 18)
- **allin_call_weak** `e1b_hu_sc`: called an all-in with high card at a 33% price (observational; t=6 rot=3 hand 8)
- **allin_call_weak** `arch:mixed_human`: called an all-in with high card at a 32% price (observational; t=6 rot=2 hand 8)
- **allin_call_weak** `arch:impulsive_gambler`: called an all-in with high card at a 31% price (computational; t=13 rot=4 hand 16)
- **overfold_strong** `arch:trapper`: folded 99 (top 2%) to one raise at a 24% price (computational; t=13 rot=0 hand 28)
- **overfold_strong** `arch:trapper`: folded AJo (top 5%) to one raise at a 28% price (observational; t=6 rot=2 hand 7)
- **allin_call_weak** `arch:trapper`: called an all-in with high card at a 34% price (observational; t=9 rot=2 hand 36)
- **allin_call_weak** `arch:overconfident`: called an all-in with high card at a 36% price (observational; t=11 rot=5 hand 26)
- **overfold_strong** `arch:overconfident`: folded 66 (top 7%) to one raise at a 29% price (computational; t=9 rot=2 hand 6)
- **overfold_strong** `arch:trapper`: folded KQs (top 7%) to one raise at a 29% price (computational; t=13 rot=4 hand 13)
- **open_then_fold_short** `arch:overconfident`: raised at 13.2 bb, then folded with 23% of its stack in (strategic; t=5 rot=3 hand 41)
- **allin_call_weak** `arch:trapper`: called an all-in with high card at a 31% price (observational; t=8 rot=4 hand 43)
- **open_then_fold_short** `e1b_hu_sc`: raised at 9.4 bb, then folded with 28% of its stack in (strategic; t=3 rot=0 hand 59)
- **open_then_fold_short** `e1b_hu_sc`: raised at 8.7 bb, then folded with 30% of its stack in (strategic; t=7 rot=4 hand 75)
- **open_then_fold_short** `e1b_hu_sc`: raised at 9.0 bb, then folded with 29% of its stack in (strategic; t=11 rot=2 hand 87)
- **open_then_fold_short** `e1b_hu_sc`: raised at 12.3 bb, then folded with 21% of its stack in (strategic; t=12 rot=1 hand 78)
- **open_then_fold_short** `e1b_hu_sc`: raised at 11.2 bb, then folded with 23% of its stack in (strategic; t=1 rot=4 hand 42)
- **open_then_fold_short** `arch:overconfident`: raised at 6.5 bb, then folded with 40% of its stack in (strategic; t=6 rot=1 hand 48)
- **open_then_fold_short** `e1b_hu_sc`: raised at 12.5 bb, then folded with 21% of its stack in (strategic; t=10 rot=5 hand 47)
- **open_then_fold_short** `e1b_hu_sc`: raised at 11.6 bb, then folded with 22% of its stack in (strategic; t=13 rot=5 hand 42)
- **open_then_fold_short** `arch:overconfident`: raised at 12.5 bb, then folded with 21% of its stack in (strategic; t=6 rot=0 hand 61)
