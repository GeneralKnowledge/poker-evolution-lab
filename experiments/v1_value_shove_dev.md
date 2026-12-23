# V1 value shove (priority 3, P0 lead 2): dev screen, STOPPED

Candidate `e1b_hu_vs` (poker/agents/l1_valueshove.py): when L1.1 (`e1b_hu_sc`) makes a value bet with no bet to call,
go all in instead of a pot-size bet; everything else is L1.1. Arm `e1b_hu_vs:4` shoves only when SPR < 4.
User chose this direction 2026-12-23 11:43Z (value shove, judged by exploiters) over a balanced shove.

Dev seed 109, 100 blocks x 9 Level 1 fields, research/level1_gate.py candidate mode vs L1.1 (results/v1/):

| arm | payout (buy-ins/SNG) | chips (bb/SNG) | worst fields |
|---|---|---|---|
| all SPR | **-0.039 [-0.068, -0.010]** | +7.5 [+5.6, +9.4] | soft -0.128, deceptive -0.108 |
| SPR < 4 | +0.001 [-0.021, +0.023] | +2.8 [+1.6, +4.0] | soft -0.045, deceptive -0.048; passive +0.092 |

Reading. P0's end-of-hand ICM gain (+0.11/+0.13) does not become payout: shoving value hands wins chips but adds
variance that tournament payout punishes, mainly against soft and deceptive fields. Limited to SPR < 4 the effect is
zero with a CI of +-0.022, so there is no gain left to confirm. Exploiter runs were not started (rule: only for an
arm that is not worse and shows a gain). Stopped at dev; no preregistration, no confirmation seeds used.
Lesson: rank P0 leads by payout screens, not end-of-hand ICM; chips and ICM-at-hand-end both overstate aggression.
