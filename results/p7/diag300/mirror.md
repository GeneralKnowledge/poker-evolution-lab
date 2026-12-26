# Self-play report: population `mirror` (diagnostic)

six identical references (with no candidate given): pure self-play, every pathology is our own.  Seed 300 (dev), 15 blocks x 6 seat rotations = 90 tournaments, preset `standard`, 65 hands per tournament. Logging-only check: 15 tournaments replayed without receipts, identical.

Seat rotation: every slot plays every seat on the same cards within a block; intervals are over blocks.

## Results by slot

| slot | agent | role | buy-ins won (return) | 95% CI | 1st | ITM | chips bb/100 | all-in adj bb/100 |
|---|---|---|---|---|---|---|---|---|
| 0 | `e1b_hu_sc` | reference | 0.940 | [0.738, 1.142] | 13.3% | 51.1% | -9.1 | -11.4 |
| 1 | `e1b_hu_sc` | reference | 0.860 | [0.681, 1.039] | 12.2% | 45.6% | -20.2 | -21.3 |
| 2 | `e1b_hu_sc` | reference | 1.073 | [0.888, 1.258] | 14.4% | 55.6% | +4.4 | -4.4 |
| 3 | `e1b_hu_sc` | reference | 1.253 | [1.030, 1.476] | 24.4% | 56.7% | +16.9 | +19.1 |
| 4 | `e1b_hu_sc` | reference | 1.020 | [0.862, 1.178] | 20.0% | 47.8% | -12.4 | -0.9 |
| 5 | `e1b_hu_sc` | reference | 0.853 | [0.671, 1.036] | 15.6% | 43.3% | -12.1 | -5.9 |

Pooled over slots with the same agent:

- `e1b_hu_sc` (slots [0, 1, 2, 3, 4, 5]): 1.000 [1.000, 1.000]

## Slot 0 (`e1b_hu_sc`) in detail

### By tournament stage

| stage | hands | chips bb/100 | ICM equity per tournament (buy-ins) |
|---|---|---|---|
| early | 1942 | +17.7 | +0.086 [-0.043, +0.215] |
| middle | 326 | -1.9 | -0.005 [-0.071, +0.060] |
| late | 1166 | -19.0 | -0.111 [-0.226, +0.005] |
| heads_up | 423 | -27.0 | -0.030 [-0.102, +0.042] |

### By position (chips)

| position | hands | bb/100 |
|---|---|---|
| UTG | 195 | +57.8 |
| HJ | 414 | -12.1 |
| CO | 567 | +45.2 |
| BTN | 757 | +26.1 |
| SB | 751 | -9.1 |
| BB | 750 | -44.4 |
| HU_BTN | 209 | +6.3 |
| HU_BB | 214 | -59.5 |

### By opponent (net chips won from each, bb per tournament)

| opponent | mean | 95% CI |
|---|---|---|
| `e1b_hu_sc` | +0.01 | [-11.45, +11.48] |

### All-in calls: 119 calls, true equity against the cards actually held 0.329 vs price 0.185; flagged by allin_call_weak: 0

### Prediction calibration (stated equity vs true equity at all-in calls, n=119, MSE 0.1338)

| stated | n | mean stated | mean true |
|---|---|---|---|
| 0.1 | 3 | 0.174 | 0.147 |
| 0.2 | 9 | 0.242 | 0.163 |
| 0.3 | 19 | 0.347 | 0.173 |
| 0.4 | 16 | 0.454 | 0.326 |
| 0.5 | 25 | 0.541 | 0.331 |
| 0.6 | 15 | 0.647 | 0.294 |
| 0.7 | 19 | 0.736 | 0.280 |
| 0.8 | 6 | 0.865 | 0.756 |
| 0.9 | 7 | 0.960 | 0.888 |

## Pathology leads (97 over 36737 decisions)

_every flag is an investigation lead, not a proven mistake._ Open any decision lead in the viewer by its tournament (t, rotation) and hand.

| agent | detector | leads |
|---|---|---|
| `e1b_hu_sc` | contradiction | 62 |
| `e1b_hu_sc` | open_then_fold_short | 20 |
| `e1b_hu_sc` | overfold_strong | 8 |
| `e1b_hu_sc` | allin_call_weak | 4 |
| `e1b_hu_sc` | size_tell | 2 |
| `e1b_hu_sc` | ignores_evidence | 1 |

### Top leads

- **overfold_strong** `e1b_hu_sc`: folded a set or two pair (both hole cards) facing a bet at a 33% price (computational; t=1 rot=2 hand 3)
- **overfold_strong** `e1b_hu_sc`: folded a set or two pair (both hole cards) facing a bet at a 33% price (computational; t=1 rot=3 hand 3)
- **overfold_strong** `e1b_hu_sc`: folded a set or two pair (both hole cards) facing a bet at a 18% price (computational; t=5 rot=5 hand 45)
- **overfold_strong** `e1b_hu_sc`: folded a set or two pair (both hole cards) facing a bet at a 25% price (observational; t=9 rot=5 hand 18)
- **allin_call_weak** `e1b_hu_sc`: called an all-in with high card at a 32% price (observational; t=6 rot=4 hand 8)
- **overfold_strong** `e1b_hu_sc`: folded 77 (top 4%) to one raise at a 22% price (computational; t=12 rot=2 hand 43)
- **overfold_strong** `e1b_hu_sc`: folded AKo (top 3%) to one raise at a 24% price (computational; t=11 rot=3 hand 9)
- **allin_call_weak** `e1b_hu_sc`: called an all-in with high card at a 30% price (observational; t=5 rot=3 hand 20)
- **overfold_strong** `e1b_hu_sc`: folded 88 (top 3%) to one raise at a 29% price (observational; t=4 rot=2 hand 14)
- **overfold_strong** `e1b_hu_sc`: folded AQo (top 6%) to one raise at a 29% price (observational; t=4 rot=2 hand 13)
- **open_then_fold_short** `e1b_hu_sc`: raised at 14.0 bb, then folded with 22% of its stack in (strategic; t=5 rot=4 hand 41)
- **open_then_fold_short** `e1b_hu_sc`: raised at 8.7 bb, then folded with 34% of its stack in (strategic; t=6 rot=3 hand 31)
- **open_then_fold_short** `e1b_hu_sc`: raised at 10.9 bb, then folded with 24% of its stack in (strategic; t=0 rot=2 hand 55)
- **open_then_fold_short** `e1b_hu_sc`: raised at 11.2 bb, then folded with 23% of its stack in (strategic; t=0 rot=3 hand 52)
- **open_then_fold_short** `e1b_hu_sc`: raised at 12.3 bb, then folded with 21% of its stack in (strategic; t=0 rot=4 hand 55)
- **open_then_fold_short** `e1b_hu_sc`: raised at 9.6 bb, then folded with 27% of its stack in (strategic; t=1 rot=4 hand 58)
- **open_then_fold_short** `e1b_hu_sc`: raised at 7.1 bb, then folded with 37% of its stack in (strategic; t=1 rot=4 hand 84)
- **open_then_fold_short** `e1b_hu_sc`: raised at 10.2 bb, then folded with 26% of its stack in (strategic; t=3 rot=3 hand 59)
- **open_then_fold_short** `e1b_hu_sc`: raised at 9.8 bb, then folded with 27% of its stack in (strategic; t=4 rot=3 hand 50)
- **open_then_fold_short** `e1b_hu_sc`: raised at 8.6 bb, then folded with 31% of its stack in (strategic; t=5 rot=0 hand 53)
- **open_then_fold_short** `e1b_hu_sc`: raised at 11.2 bb, then folded with 23% of its stack in (strategic; t=7 rot=5 hand 56)
- **open_then_fold_short** `e1b_hu_sc`: raised at 9.9 bb, then folded with 26% of its stack in (strategic; t=8 rot=5 hand 75)
- **open_then_fold_short** `e1b_hu_sc`: raised at 12.4 bb, then folded with 21% of its stack in (strategic; t=10 rot=3 hand 57)
- **open_then_fold_short** `e1b_hu_sc`: raised at 9.5 bb, then folded with 27% of its stack in (strategic; t=0 rot=0 hand 48)
- **open_then_fold_short** `e1b_hu_sc`: raised at 13.0 bb, then folded with 20% of its stack in (strategic; t=11 rot=2 hand 46)
