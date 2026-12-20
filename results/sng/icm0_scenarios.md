# SNG-ICM0 decision charts

Share of starting combos (%) that shove or call; `chips` = chip-EV twin, `icm` = ICM0. Prizes 3.0/1.8/1.2 buy-ins for 1st-3rd (heads-up 3.0/1.8). Built from real PokerKit states (`sng/scenarios.py`); opponents are modelled as chip-EV callers (see `poker/agents/icm0.py`).

## Push/fold, 6 left, equal stacks, folded to the hero

| Position | 3 bb chips / ICM | 5 bb chips / ICM | 8 bb chips / ICM | 10 bb chips / ICM | 12 bb chips / ICM |
|---|---|---|---|---|---|
| UTG | 30.6 / 12.7 | 27.0 / 8.9 | 22.8 / 5.9 | 13.1 / 5.9 | 10.6 / 5.1 |
| HJ | 40.3 / 18.4 | 28.2 / 12.2 | 26.1 / 8.7 | 16.7 / 6.2 | 11.3 / 5.4 |
| CO | 53.2 / 22.3 | 35.4 / 14.0 | 26.4 / 10.9 | 24.0 / 8.9 | 21.9 / 7.7 |
| BTN | 63.5 / 32.3 | 44.2 / 18.3 | 33.6 / 13.6 | 26.4 / 11.9 | 26.2 / 10.3 |
| SB | 71.9 / 49.5 | 69.8 / 36.8 | 75.0 / 33.3 | 64.4 / 30.0 | 55.4 / 28.7 |

## Bubble (4 left, 3 paid)

- button shove with 5 bb, others 25 bb: chips 44.2%, ICM 24.6%
- button shove with 8 bb, others 25 bb: chips 33.6%, ICM 13.6%
- button shove with 12 bb, others 25 bb: chips 26.2%, ICM 8.7%
- big blind 20 bb calls a 40 bb chip leader's small-blind shove: chips 13.7%, ICM 0.5%
- big blind 40 bb (chip leader) calls a 5 bb small-blind shove: chips 70.4%, ICM 65.9%
- big blind 20 bb calls a 5 bb small-blind shove: chips 70.4%, ICM 63.2%

## Short-stack survival (small blind, big blind has 25 bb)

- 4 left, 1.5 bb: chips 96.4%, ICM 95.2%
- 4 left, 3 bb: chips 71.9%, ICM 62.3%
- 6 left, 1.5 bb: chips 96.4%, ICM 96.1%
- 6 left, 3 bb: chips 71.9%, ICM 70.1%

## Heads-up (ICM = chips there)

- button shove with 5 bb: chips 64.1%, ICM 64.1%
- button shove with 10 bb: chips 48.4%, ICM 48.4%
- big blind calls a 5 bb shove: chips 43.3%, ICM 43.9%
- big blind calls a 10 bb shove: chips 32.7%, ICM 32.7%
