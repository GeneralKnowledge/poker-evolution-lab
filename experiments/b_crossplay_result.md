# Instrument B result: frozen-agent cross-play ranking on seed 9921

Pre-registration: experiments/b_crossplay_prereg.md (frozen at 571b80f, before 9921 was played).
Full output: results/crossplay/b_9921.json. Histories: project files poker-crossplay/b9921.
Diagnostic only: nothing here promotes an agent or changes L1.1.

Roster v1, 45 pairs, 3v3 [i,j,i,j,i,j], 60 blocks per pair x 6 seat rotations (21,600 tournaments).
Primary estimator: RP1 `board` (all-in expectation + board-card AIVAT); raw beside it.

## Ranking (aggregate payout per seat minus 1 buy-in, mean over the nine opponents)

| Rank (95% interval) | Agent | board | raw |
|---|---|---|---|
| 1 [1,1] | T1-icm | +0.236 [+0.214, +0.257] | +0.227 [+0.199, +0.254] |
| 2 [2,2] | T1-payout | +0.139 [+0.122, +0.156] | +0.137 [+0.106, +0.168] |
| 3 [3,3] | ICM0 | +0.040 [+0.025, +0.054] | +0.037 [+0.017, +0.058] |
| 4 [4,4] | **L1.1** (champion) | +0.008 [-0.010, +0.026] | +0.007 [-0.019, +0.032] |
| 5 [5,5] | L1.0 | -0.004 [-0.018, +0.009] | -0.001 [-0.021, +0.020] |
| 6 [6,7] | E1-B | -0.032 [-0.046, -0.018] | -0.026 [-0.046, -0.005] |
| 7 [6,7] | ICM0-chips | -0.039 [-0.058, -0.021] | -0.043 [-0.071, -0.014] |
| 8 [8,8] | E1-A | -0.093 [-0.105, -0.081] | -0.087 [-0.108, -0.066] |
| 9 [9,10] | M2-aggressive | -0.120 [-0.141, -0.099] | -0.120 [-0.149, -0.091] |
| 10 [9,10] | PPO-s48 | -0.130 [-0.158, -0.101] | -0.132 [-0.172, -0.092] |

Rank intervals resample blocks with all cells together, so they are narrower than the aggregate intervals
suggest (the agents share cards; their aggregates move together). Raw rank intervals are wider (L1.1 [3,5]) but
give the same order. Claims allowed by the prereg: T1-icm > T1-payout > ICM0 > L1.1 > L1.0 > {E1-B, ICM0-chips}
> E1-A > {M2-aggressive, PPO-s48}.

## Head to head against L1.1 (payout per seat of the other agent; Holm over nine)

| Agent | vs L1.1 | Holm p | Verdict |
|---|---|---|---|
| T1-icm | +0.230 [+0.195, +0.265] | <1e-5 | beats L1.1 |
| T1-payout | +0.093 [+0.061, +0.125] | <1e-5 | beats L1.1 |
| L1.0 | +0.014 [-0.019, +0.048] | 0.67 | no difference |
| ICM0 | +0.013 [-0.014, +0.040] | 0.67 | no difference |
| E1-B | -0.025 [-0.060, +0.010] | 0.48 | no difference |
| ICM0-chips | -0.069 [-0.104, -0.033] | 6e-4 | loses to L1.1 |
| E1-A | -0.084 [-0.120, -0.048] | 2e-5 | loses to L1.1 |
| M2-aggressive | -0.103 [-0.136, -0.070] | <1e-5 | loses to L1.1 |
| PPO-s48 | -0.144 [-0.187, -0.101] | <1e-5 | loses to L1.1 |

No agent beats L1.1 while ranking below it. Chips: T1-icm also wins chips from L1.1 (L1.1 -6.7 [-8.8, -4.6]
per seat), T1-payout does not (L1.1 +1.0 [-0.5, +2.6]): T1-payout's edge is in payout only.

## Matrix (row's payout per seat against column, board; bold = 95% interval excludes 0)

| row vs column | T1-icm | T1-payout | ICM0 | L1.1 | L1.0 | E1-B | ICM0-chips | E1-A | M2-aggressive | PPO-s48 |
|---|---|---|---|---|---|---|---|---|---|---|
| T1-icm | · | **+0.07** | **+0.17** | **+0.23** | **+0.27** | **+0.28** | **+0.18** | **+0.30** | **+0.39** | **+0.23** |
| T1-payout | **-0.07** | · | **+0.04** | **+0.09** | **+0.18** | **+0.20** | **+0.11** | **+0.23** | **+0.27** | **+0.19** |
| ICM0 | **-0.17** | **-0.04** | · | +0.01 | +0.02 | **+0.04** | **+0.09** | **+0.13** | **+0.14** | **+0.13** |
| L1.1 | **-0.23** | **-0.10** | -0.01 | · | -0.02 | +0.02 | **+0.07** | **+0.08** | **+0.10** | **+0.15** |
| L1.0 | **-0.27** | **-0.18** | -0.02 | +0.01 | · | +0.03 | **+0.05** | **+0.08** | **+0.11** | **+0.15** |
| E1-B | **-0.28** | **-0.20** | **-0.04** | -0.02 | **-0.04** | · | **+0.04** | **+0.08** | **+0.07** | **+0.11** |
| ICM0-chips | **-0.18** | **-0.12** | **-0.08** | **-0.07** | **-0.05** | **-0.04** | · | +0.04 | **+0.06** | **+0.08** |
| E1-A | **-0.30** | **-0.23** | **-0.13** | **-0.08** | **-0.08** | **-0.08** | -0.03 | · | -0.00 | **+0.10** |
| M2-aggressive | **-0.38** | **-0.27** | **-0.14** | **-0.10** | **-0.11** | **-0.07** | **-0.06** | +0.00 | · | +0.04 |
| PPO-s48 | **-0.23** | **-0.19** | **-0.13** | **-0.14** | **-0.15** | **-0.11** | **-0.08** | **-0.10** | -0.04 | · |

## Structure

- No cycles: the meta-game is close to transitive.
- Maximum-entropy Nash and alpha-Rank (alpha 50, m 50) both put all mass on T1-icm. L1.1's payoff against that
  Nash is -0.229 per seat.
- antisymmetry_max_error 0.175 (the documented W limitation; each side uses its own estimate).

## Reading

The question carried from seeds 360 and 9920 is answered: inside these 3v3 tables both SNG-T1 neural policies
beat L1.1 head to head, T1-icm by about 0.23 buy-ins per seat, and T1-icm ranks first against every roster agent.
L1.1 and L1.0 are indistinguishable here, as on 9908. This is a result for 3v3 tables of this roster only: it
says nothing about the Level 1 fields, six-seat mixed fields or human play, and it is not a promotion case.
