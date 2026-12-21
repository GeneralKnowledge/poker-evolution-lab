# Named requirements added 21 Dec 2026 (user), mapped to the grand plan

These extend M3-M7; they do not replace the grand plan or any frozen gate.

## R-A Behavioural regime detection and sizing interpretation (20:54) - M3, M4, M5, M7

- A player is a mixture over behavioural states (normal, premium-heavy oversized aggression, uncontrolled /
  tilt aggression), conditional on the situation (stack depth). An unusual action updates the mixture; it never
  assigns a permanent label. A 3-4 bb shove with any pair is often correct and must not be read as tilt.
- Bet size is read only when it is measured to relate to hand strength for that player; otherwise ignored.
  Never assume "big = strong", "big = weak" or "big = random".
- M4 estimates the range behind a shove from earlier actions, stack in bb, position, stage, sizing history and
  recent change, with explicit uncertainty; thin evidence -> the reference decides (recorded).
- M5 scenarios (scenario_pop.py): premium jammer, short-stack shover, tilt spiral, desperate, wild overbettor,
  same-size deceptive sizer, tight-aggressive-tight switcher, conservative after big commitment, targeter;
  abrupt and gradual; fixed twins.
- Target table: four competent players + one lunatic (`--fieldset lunatic`).
- M7: check whether these patterns exist in real human histories.
- Sizing screen must report safety against good opponents and value lost against weak ones.

## R-B Stack- and Tournament-Aware Strategy (20:58) - shared foundation for M4 and M6

- Own stack, each opponent's stack, effective stack per opponent, ICM cost of losing to each, pressure we can
  apply to each (poker/stack_geometry.py). Depth bands are labels, not thresholds.
- Shove ranges differ from calling ranges; set mining is valued by price vs effective stack behind (11.8%).
- Judged by EV and tournament payout, not by whether decisions look sensible.
- Stack-strategy suite (research/stack_suite.py): 100 bb vs five short stacks; 100 vs 100; 20 bb vs chip
  leader; 10 bb pocket pair; 5 bb marginal ace; 2 bb near the blinds; small pair cheap flop deep; 77 vs short
  shove; big-stack open meets a 3-bet; short stack finally finds a hand. Each across positions, antes, payout
  stage and opponent type.
- Milestone additions: M3 ranges vs stack/position/effective stack/stage; M4 EV with stack geometry, implied
  odds, fold equity; M5 risk-taking changes when short, dominant or desperate; M6 chip-leader pressure, survival,
  bubble; M7 the same in human histories.

## R-C Deep structures (21:04)

- Structures are ranked by starting effective depth in big blinds (`SNGConfig.starting_depth_bb`,
  `sng.config.by_depth()`), target 150-300 bb with regular blind increases, 50/30/20 or 65/35.
- Presets deep150, deep200, deep300, deep200_6535 (DEEP_LEVELS, 15 hands per level).
- The Level 1 contract stays on the `standard` preset (75 bb) until the user changes it; deep results are
  reported separately.
- Standing rule unchanged: no bot play on real-money sites; play money / simulator / consenting private games /
  platforms that explicitly permit bots only.
