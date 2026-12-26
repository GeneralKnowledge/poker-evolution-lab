# Self-play report: population `changing_fixed` (evaluation)

fixed twins of 'changing' (same styles, change switched off): splits 'beats the style' from 'copes with the change'.  Seed 300 (dev), 15 blocks x 6 seat rotations = 90 tournaments, preset `standard`, 78 hands per tournament. Logging-only check: 15 tournaments replayed without receipts, identical.

Seat rotation: every slot plays every seat on the same cards within a block; intervals are over blocks.

## Results by slot

| slot | agent | role | buy-ins won (return) | 95% CI | 1st | ITM | chips bb/100 | all-in adj bb/100 |
|---|---|---|---|---|---|---|---|---|
| 0 | `e1b_hu_sc` | reference | 1.153 | [0.811, 1.496] | 28.9% | 47.8% | +13.8 | +11.2 |
| 1 | `scn:switcher3,fixed` | scn:switcher3,fixed | 0.967 | [0.746, 1.188] | 14.4% | 50.0% | -12.2 | -8.8 |
| 2 | `adv:tilt,fixed` | adv:tilt,fixed | 0.880 | [0.661, 1.099] | 14.4% | 45.6% | -11.2 | -14.0 |
| 3 | `adv:drifter,fixed` | adv:drifter,fixed | 0.960 | [0.763, 1.157] | 16.7% | 45.6% | -9.6 | -2.0 |
| 4 | `arch:fit_or_fold_nit` | arch:fit_or_fold_nit | 0.987 | [0.773, 1.200] | 12.2% | 55.6% | -5.3 | -11.7 |
| 5 | `scn:tilt_spiral,fixed` | scn:tilt_spiral,fixed | 1.053 | [0.905, 1.201] | 13.3% | 55.6% | +1.6 | +5.6 |

## Slot 0 (`e1b_hu_sc`) in detail

### By tournament stage

| stage | hands | chips bb/100 | ICM equity per tournament (buy-ins) |
|---|---|---|---|
| early | 1966 | +18.3 | +0.028 [-0.127, +0.184] |
| middle | 310 | +22.7 | +0.024 [-0.090, +0.138] |
| late | 1145 | +8.1 | +0.013 [-0.117, +0.143] |
| heads_up | 539 | +47.1 | +0.088 [+0.004, +0.171] |

### By position (chips)

| position | hands | bb/100 |
|---|---|---|
| UTG | 238 | +12.4 |
| HJ | 407 | +26.0 |
| CO | 564 | +48.5 |
| BTN | 739 | +56.0 |
| SB | 739 | -4.2 |
| BB | 734 | -36.6 |
| HU_BTN | 274 | +31.1 |
| HU_BB | 265 | +63.7 |

### By opponent (net chips won from each, bb per tournament)

| opponent | mean | 95% CI |
|---|---|---|
| `adv:drifter,fixed` | +0.80 | [-4.55, +6.15] |
| `adv:tilt,fixed` | +3.40 | [-1.44, +8.23] |
| `arch:fit_or_fold_nit` | +2.30 | [-3.48, +8.08] |
| `scn:switcher3,fixed` | -2.74 | [-7.72, +2.23] |
| `scn:tilt_spiral,fixed` | +4.87 | [+1.08, +8.66] |

### All-in calls: 131 calls, true equity against the cards actually held 0.396 vs price 0.196; flagged by allin_call_weak: 3

### Prediction calibration (stated equity vs true equity at all-in calls, n=131, MSE 0.1101)

| stated | n | mean stated | mean true |
|---|---|---|---|
| 0.1 | 1 | 0.181 | 0.296 |
| 0.2 | 12 | 0.260 | 0.170 |
| 0.3 | 16 | 0.338 | 0.208 |
| 0.4 | 21 | 0.446 | 0.295 |
| 0.5 | 23 | 0.549 | 0.269 |
| 0.6 | 22 | 0.646 | 0.477 |
| 0.7 | 14 | 0.750 | 0.340 |
| 0.8 | 11 | 0.848 | 0.710 |
| 0.9 | 11 | 0.955 | 0.971 |

## Pathology leads (36 over 35881 decisions)

_every flag is an investigation lead, not a proven mistake._ Open any decision lead in the viewer by its tournament (t, rotation) and hand.

| agent | detector | leads |
|---|---|---|
| `scn:switcher3,fixed` | allin_call_weak | 2 |
| `scn:switcher3,fixed` | size_tell | 2 |
| `scn:switcher3,fixed` | overfold_strong | 1 |
| `scn:switcher3,fixed` | open_then_fold_short | 1 |
| `scn:tilt_spiral,fixed` | allin_call_weak | 2 |
| `scn:tilt_spiral,fixed` | size_tell | 2 |
| `scn:tilt_spiral,fixed` | overfold_strong | 1 |
| `scn:tilt_spiral,fixed` | open_then_fold_short | 1 |
| `adv:drifter,fixed` | size_tell | 2 |
| `adv:drifter,fixed` | allin_call_weak | 1 |
| `adv:drifter,fixed` | open_then_fold_short | 1 |
| `e1b_hu_sc` | open_then_fold_short | 4 |
| `e1b_hu_sc` | allin_call_weak | 3 |
| `e1b_hu_sc` | size_tell | 1 |
| `adv:tilt,fixed` | allin_call_weak | 3 |
| `adv:tilt,fixed` | open_then_fold_short | 2 |
| `adv:tilt,fixed` | size_tell | 2 |
| `arch:fit_or_fold_nit` | open_then_fold_short | 2 |
| `arch:fit_or_fold_nit` | size_tell | 2 |
| `arch:fit_or_fold_nit` | wrong_target | 1 |

### Top leads

- **overfold_strong** `scn:switcher3,fixed`: folded a set or two pair (both hole cards) facing a bet at a 32% price (observational; t=14 rot=0 hand 16)
- **overfold_strong** `scn:tilt_spiral,fixed`: folded a set or two pair (both hole cards) facing a bet at a 32% price (observational; t=14 rot=2 hand 16)
- **allin_call_weak** `adv:drifter,fixed`: called an all-in with high card at a 35% price (observational; t=5 rot=4 hand 20)
- **allin_call_weak** `e1b_hu_sc`: called an all-in with high card at a 33% price (computational; t=4 rot=2 hand 29)
- **allin_call_weak** `adv:tilt,fixed`: called an all-in with high card at a 31% price (observational; t=7 rot=5 hand 58)
- **open_then_fold_short** `adv:drifter,fixed`: raised at 9.9 bb, then folded with 32% of its stack in (strategic; t=12 rot=3 hand 57)
- **open_then_fold_short** `adv:tilt,fixed`: raised at 9.3 bb, then folded with 32% of its stack in (strategic; t=14 rot=2 hand 37)
- **open_then_fold_short** `e1b_hu_sc`: raised at 13.6 bb, then folded with 22% of its stack in (strategic; t=14 rot=3 hand 37)
- **open_then_fold_short** `scn:tilt_spiral,fixed`: raised at 10.6 bb, then folded with 25% of its stack in (strategic; t=2 rot=0 hand 51)
- **open_then_fold_short** `e1b_hu_sc`: raised at 12.8 bb, then folded with 20% of its stack in (strategic; t=3 rot=3 hand 50)
- **open_then_fold_short** `arch:fit_or_fold_nit`: raised at 8.7 bb, then folded with 30% of its stack in (strategic; t=0 rot=4 hand 45)
- **open_then_fold_short** `adv:tilt,fixed`: raised at 9.5 bb, then folded with 27% of its stack in (strategic; t=5 rot=0 hand 41)
- **open_then_fold_short** `e1b_hu_sc`: raised at 11.5 bb, then folded with 23% of its stack in (strategic; t=5 rot=5 hand 41)
- **open_then_fold_short** `e1b_hu_sc`: raised at 9.9 bb, then folded with 26% of its stack in (strategic; t=13 rot=2 hand 41)
- **open_then_fold_short** `scn:switcher3,fixed`: raised at 11.7 bb, then folded with 22% of its stack in (strategic; t=13 rot=4 hand 41)
- **open_then_fold_short** `arch:fit_or_fold_nit`: raised at 9.2 bb, then folded with 27% of its stack in (strategic; t=7 rot=5 hand 31)
- **allin_call_weak** `e1b_hu_sc`: called an all-in with high card at a 35% price (observational; t=11 rot=3 hand 61)
- **allin_call_weak** `e1b_hu_sc`: called an all-in with high card at a 35% price (observational; t=1 rot=2 hand 72)
- **allin_call_weak** `scn:switcher3,fixed`: called an all-in with high card at a 33% price (observational; t=2 rot=1 hand 75)
- **allin_call_weak** `adv:tilt,fixed`: called an all-in with high card at a 33% price (observational; t=9 rot=2 hand 44)
- **allin_call_weak** `scn:tilt_spiral,fixed`: called an all-in with high card at a 32% price (observational; t=9 rot=5 hand 44)
- **allin_call_weak** `scn:tilt_spiral,fixed`: called an all-in with high card at a 32% price (observational; t=0 rot=0 hand 83)
- **allin_call_weak** `scn:switcher3,fixed`: called an all-in with high card at a 31% price (observational; t=6 rot=4 hand 30)
- **allin_call_weak** `adv:tilt,fixed`: called an all-in with high card at a 31% price (observational; t=0 rot=0 hand 65)
- **size_tell** `e1b_hu_sc`: big bets shown down: 1% high card (n=162): size reveals hand (strategic; 0 examples)
