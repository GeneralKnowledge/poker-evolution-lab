# Self-play report: population `changing` (evaluation)

opponents that change behaviour during the tournament (abrupt, gradual, loss-triggered); truth logged for adaptation scoring.  Seed 300 (dev), 15 blocks x 6 seat rotations = 90 tournaments, preset `standard`, 74 hands per tournament. Logging-only check: 15 tournaments replayed without receipts, identical.

Seat rotation: every slot plays every seat on the same cards within a block; intervals are over blocks.

## Results by slot

| slot | agent | role | buy-ins won (return) | 95% CI | 1st | ITM | chips bb/100 | all-in adj bb/100 |
|---|---|---|---|---|---|---|---|---|
| 0 | `e1b_hu_sc` | reference | 1.080 | [0.837, 1.323] | 23.3% | 48.9% | +5.5 | +7.7 |
| 1 | `scn:switcher3` | scn:switcher3 | 0.960 | [0.717, 1.203] | 17.8% | 47.8% | -5.5 | +0.7 |
| 2 | `adv:tilt` | adv:tilt | 1.007 | [0.842, 1.172] | 14.4% | 52.2% | -5.2 | -11.8 |
| 3 | `adv:drifter` | adv:drifter | 0.933 | [0.791, 1.076] | 14.4% | 47.8% | -9.4 | -3.9 |
| 4 | `arch:fit_or_fold_nit,shift=tilter@25` | arch:fit_or_fold_nit,shift=tilter@25 | 0.920 | [0.748, 1.092] | 13.3% | 47.8% | -10.6 | -14.5 |
| 5 | `scn:tilt_spiral` | scn:tilt_spiral | 1.100 | [0.905, 1.295] | 16.7% | 55.6% | -2.1 | +0.7 |

## Slot 0 (`e1b_hu_sc`) in detail

### By tournament stage

| stage | hands | chips bb/100 | ICM equity per tournament (buy-ins) |
|---|---|---|---|
| early | 1968 | +7.0 | +0.003 [-0.114, +0.120] |
| middle | 254 | +40.6 | +0.049 [-0.004, +0.101] |
| late | 1021 | -0.3 | -0.034 [-0.205, +0.137] |
| heads_up | 717 | +18.4 | +0.062 [-0.008, +0.131] |

### By position (chips)

| position | hands | bb/100 |
|---|---|---|
| UTG | 234 | -17.8 |
| HJ | 391 | +27.5 |
| CO | 550 | +32.6 |
| BTN | 689 | +63.6 |
| SB | 692 | -42.0 |
| BB | 687 | -22.6 |
| HU_BTN | 365 | +13.3 |
| HU_BB | 352 | +23.8 |

### By opponent (net chips won from each, bb per tournament)

| opponent | mean | 95% CI |
|---|---|---|
| `adv:drifter` | +2.13 | [-3.34, +7.61] |
| `adv:tilt` | +2.10 | [-2.29, +6.49] |
| `arch:fit_or_fold_nit,shift=tilter@25` | +0.44 | [-4.87, +5.75] |
| `scn:switcher3` | -4.69 | [-9.35, -0.03] |
| `scn:tilt_spiral` | +4.13 | [+0.42, +7.84] |

### All-in calls: 139 calls, true equity against the cards actually held 0.404 vs price 0.199; flagged by allin_call_weak: 1

### Prediction calibration (stated equity vs true equity at all-in calls, n=139, MSE 0.1077)

| stated | n | mean stated | mean true |
|---|---|---|---|
| 0.1 | 1 | 0.181 | 0.246 |
| 0.2 | 18 | 0.261 | 0.228 |
| 0.3 | 17 | 0.359 | 0.292 |
| 0.4 | 17 | 0.451 | 0.269 |
| 0.5 | 31 | 0.550 | 0.287 |
| 0.6 | 28 | 0.644 | 0.550 |
| 0.7 | 11 | 0.744 | 0.448 |
| 0.8 | 5 | 0.856 | 0.505 |
| 0.9 | 11 | 0.944 | 0.958 |

## Behavioural adaptation (opponents with a recorded switch)

| agent | opponent | opp raise rate before -> after | agent fold rate vs it before -> after | n facing |
|---|---|---|---|---|
| `adv:tilt` | `scn:switcher3` | 18% -> 32% | 85% -> 71% | 208 / 257 |
| `adv:drifter` | `scn:switcher3` | 18% -> 32% | 66% -> 54% | 216 / 182 |
| `arch:fit_or_fold_nit,shift=tilter@25` | `scn:switcher3` | 18% -> 32% | 73% -> 55% | 140 / 165 |
| `scn:tilt_spiral` | `scn:switcher3` | 18% -> 32% | 68% -> 46% | 133 / 153 |
| `e1b_hu_sc` | `scn:switcher3` | 18% -> 32% | 43% -> 54% | 102 / 190 |
| `scn:tilt_spiral` | `arch:fit_or_fold_nit,shift=tilter@25` | 19% -> 18% | 84% -> 75% | 245 / 163 |
| `e1b_hu_sc` | `arch:fit_or_fold_nit,shift=tilter@25` | 19% -> 18% | 65% -> 65% | 236 / 143 |
| `e1b_hu_sc` | `scn:tilt_spiral` | 21% -> 26% | 76% -> 74% | 190 / 74 |
| `scn:switcher3` | `scn:tilt_spiral` | 21% -> 26% | 67% -> 66% | 172 / 41 |
| `scn:switcher3` | `arch:fit_or_fold_nit,shift=tilter@25` | 19% -> 18% | 68% -> 52% | 160 / 115 |
| `adv:tilt` | `arch:fit_or_fold_nit,shift=tilter@25` | 19% -> 18% | 57% -> 42% | 164 / 128 |
| `adv:drifter` | `arch:fit_or_fold_nit,shift=tilter@25` | 19% -> 18% | 35% -> 35% | 83 / 102 |
| `adv:tilt` | `scn:tilt_spiral` | 21% -> 26% | 68% -> 64% | 173 / 45 |
| `adv:drifter` | `scn:tilt_spiral` | 21% -> 26% | 52% -> 69% | 145 / 36 |
| `arch:fit_or_fold_nit,shift=tilter@25` | `scn:tilt_spiral` | 21% -> 26% | 43% -> 45% | 90 / 33 |
| `adv:drifter` | `adv:tilt` | 21% -> 36% | 77% -> 90% | 69 / 29 |
| `arch:fit_or_fold_nit,shift=tilter@25` | `adv:tilt` | 21% -> 36% | 70% -> 57% | 66 / 28 |
| `scn:tilt_spiral` | `adv:tilt` | 21% -> 36% | 58% -> 47% | 57 / 15 |
| `e1b_hu_sc` | `adv:tilt` | 21% -> 36% | 56% -> 54% | 55 / 13 |
| `scn:switcher3` | `adv:tilt` | 21% -> 36% | 39% -> 35% | 33 / 23 |

## Pathology leads (40 over 34368 decisions)

_every flag is an investigation lead, not a proven mistake._ Open any decision lead in the viewer by its tournament (t, rotation) and hand.

| agent | detector | leads |
|---|---|---|
| `scn:tilt_spiral` | open_then_fold_short | 2 |
| `scn:tilt_spiral` | size_tell | 2 |
| `scn:tilt_spiral` | overfold_strong | 1 |
| `arch:fit_or_fold_nit,shift=tilter@25` | size_tell | 2 |
| `arch:fit_or_fold_nit,shift=tilter@25` | overfold_strong | 1 |
| `arch:fit_or_fold_nit,shift=tilter@25` | allin_call_weak | 1 |
| `arch:fit_or_fold_nit,shift=tilter@25` | ignores_evidence | 1 |
| `arch:fit_or_fold_nit,shift=tilter@25` | open_then_fold_short | 1 |
| `arch:fit_or_fold_nit,shift=tilter@25` | wrong_target | 1 |
| `scn:switcher3` | allin_call_weak | 6 |
| `scn:switcher3` | open_then_fold_short | 3 |
| `scn:switcher3` | size_tell | 2 |
| `scn:switcher3` | overfold_strong | 1 |
| `e1b_hu_sc` | open_then_fold_short | 4 |
| `e1b_hu_sc` | allin_call_weak | 1 |
| `e1b_hu_sc` | overfold_strong | 1 |
| `e1b_hu_sc` | size_tell | 1 |
| `adv:tilt` | open_then_fold_short | 3 |
| `adv:tilt` | size_tell | 2 |
| `adv:tilt` | ignores_evidence | 1 |
| `adv:tilt` | allin_call_weak | 1 |
| `adv:drifter` | size_tell | 2 |

### Top leads

- **overfold_strong** `scn:tilt_spiral`: folded a set or two pair (both hole cards) facing a bet at a 32% price (observational; t=14 rot=2 hand 16)
- **overfold_strong** `arch:fit_or_fold_nit,shift=tilter@25`: folded ATo (top 8%) to one raise at a 20% price (computational; t=12 rot=1 hand 10)
- **allin_call_weak** `arch:fit_or_fold_nit,shift=tilter@25`: called an all-in with high card at a 33% price (observational; t=12 rot=1 hand 25)
- **allin_call_weak** `scn:switcher3`: called an all-in with high card at a 31% price (observational; t=9 rot=1 hand 38)
- **allin_call_weak** `e1b_hu_sc`: called an all-in with high card at a 33% price (computational; t=4 rot=2 hand 29)
- **overfold_strong** `scn:switcher3`: folded AJo (top 5%) to one raise at a 25% price (computational; t=8 rot=5 hand 17)
- **allin_call_weak** `scn:switcher3`: called an all-in with high card at a 34% price (computational; t=1 rot=2 hand 43)
- **overfold_strong** `e1b_hu_sc`: folded ATo (top 8%) to one raise at a 27% price (computational; t=4 rot=1 hand 25)
- **open_then_fold_short** `scn:tilt_spiral`: raised at 10.2 bb, then folded with 30% of its stack in (strategic; t=4 rot=1 hand 50)
- **open_then_fold_short** `adv:tilt`: raised at 10.5 bb, then folded with 30% of its stack in (strategic; t=12 rot=4 hand 57)
- **open_then_fold_short** `e1b_hu_sc`: raised at 12.1 bb, then folded with 26% of its stack in (strategic; t=5 rot=0 hand 41)
- **open_then_fold_short** `scn:switcher3`: raised at 11.8 bb, then folded with 26% of its stack in (strategic; t=5 rot=4 hand 41)
- **ignores_evidence** `arch:fit_or_fold_nit,shift=tilter@25`: called scn:tilt_spiral's shove with 43o after it had shown 3 shoves, all top-15% (observational; t=8 rot=3 hand 67)
- **open_then_fold_short** `e1b_hu_sc`: raised at 9.6 bb, then folded with 31% of its stack in (strategic; t=14 rot=3 hand 37)
- **open_then_fold_short** `scn:switcher3`: raised at 11.9 bb, then folded with 22% of its stack in (strategic; t=11 rot=0 hand 54)
- **open_then_fold_short** `scn:tilt_spiral`: raised at 8.8 bb, then folded with 30% of its stack in (strategic; t=0 rot=0 hand 45)
- **open_then_fold_short** `e1b_hu_sc`: raised at 11.9 bb, then folded with 22% of its stack in (strategic; t=1 rot=0 hand 49)
- **open_then_fold_short** `scn:switcher3`: raised at 10.1 bb, then folded with 26% of its stack in (strategic; t=11 rot=1 hand 40)
- **open_then_fold_short** `e1b_hu_sc`: raised at 11.9 bb, then folded with 22% of its stack in (strategic; t=0 rot=2 hand 68)
- **open_then_fold_short** `adv:tilt`: raised at 11.0 bb, then folded with 23% of its stack in (strategic; t=1 rot=0 hand 30)
- **open_then_fold_short** `adv:tilt`: raised at 7.8 bb, then folded with 32% of its stack in (strategic; t=3 rot=4 hand 34)
- **open_then_fold_short** `arch:fit_or_fold_nit,shift=tilter@25`: raised at 9.2 bb, then folded with 27% of its stack in (strategic; t=7 rot=5 hand 31)
- **allin_call_weak** `scn:switcher3`: called an all-in with high card at a 34% price (observational; t=12 rot=1 hand 41)
- **ignores_evidence** `adv:tilt`: called scn:tilt_spiral's shove with T9o after it had shown 2 shoves, all top-15% (observational; t=2 rot=2 hand 129)
- **allin_call_weak** `scn:switcher3`: called an all-in with high card at a 32% price (observational; t=6 rot=0 hand 69)
