# W4 ladder rung 1: population-known oracle on 9970 (prereg experiments/w4_replication_prereg.md, frozen 0029adf)

Arm `pop_post_facing` (w4pop:<field>), 50 blocks x 6 rotations x 10 fields, same deals as the replication.
Reports: `results/w4/pop_9970.json` (w4_ladder_report.py), `results/w4/pop_logs_9970.json` (w4_fair_logs.py, poplog).

## P1 / P3: payout per SNG vs L1.1 (board+deal AIVAT)

| Field (programs) | Pop oracle | Fair oracle | fair - pop |
|---|---|---|---|
| soft (5) | +0.224 | +0.198 | -0.026 [-0.074, +0.023] |
| competent (5) | +0.416 | +0.486 | **+0.070 [+0.018, +0.123]** |
| deceptive (5) | +0.312 | +0.287 | -0.025 [-0.088, +0.038] |
| weak_mixed (5) | +0.125 | +0.233 | **+0.108 [+0.044, +0.171]** |
| station, passive, LAG, fit-fold (1 each) | identical to fair (stateless programs: same decisions) | | 0 |
| t1 (1) | +0.075 | +0.074 | 0.000 |
| weak_beginner (1) | **-0.047** | +0.376 | **+0.423 [+0.302, +0.545]** (bug, below) |
| **Pooled** | **+0.241 [+0.206, +0.276]**, chips +13.7 | +0.288 | +0.048 [+0.029, +0.066] |

P2 share of the fair oracle's gain: pooled 0.84 [0.77, 0.90]; multi-program fields 0.89 [0.80, 0.99]; single-program
0.69 [0.58, 0.79] (all of the single-program shortfall is the beginner field).

## The beginner bug (amendment in the prereg, 04:30 UTC)

weak:beginner draws its mode and bet size at the start of every hand. The frozen population oracle built each
program from the same RNG state every hand, so it modelled the beginner as ONE fixed mode (same-state bias +0.13,
worse than L1.1's +0.07; bits on the true hand negative). The frozen fair oracle copied opponents after that draw,
so it knew the hand's random mode: private random state the fair rules exclude. Both are fixed as `w4fair2` and
`w4pop2` (poker/agents/w4_bank.py) and are being rerun on beginner, mixed and deceptive. Until then: the fair
oracle's beginner +0.38 is partly privileged, and the population oracle's beginner and mixed numbers are a bug.
Excluding the beginner field, pop recovers ~0.94 of fair (point estimates; the mixed field still holds one beginner).

## P4: same-state diagnostics, kept by failure type

| Group | Field | equity error L1.1 / fair / pop | bias L1.1 / fair / pop |
|---|---|---|---|
| Bias | station | 0.203 / 0.109 / 0.109 | +0.144 / +0.027 / +0.027 |
| | passive | 0.203 / 0.115 / 0.115 | +0.145 / +0.025 / +0.025 |
| | fit-fold | 0.180 / 0.121 / 0.121 | +0.112 / +0.010 / +0.010 |
| Uncertainty | competent | 0.210 / 0.128 / 0.135 | +0.022 / +0.016 / +0.018 |
| | t1 | 0.221 / 0.117 / 0.128 | +0.021 / +0.011 / +0.024 |
| Hard to read | soft | 0.208 / 0.148 / 0.163 | +0.016 / +0.021 / +0.024 |
| | competent | (above) | |
| | LAG | 0.200 / 0.178 / 0.178 | -0.025 / +0.011 / +0.011 |

Reading so far (user's table): in the multi-program fields, knowing only the population recovers ~90% of what
knowing each player's exact program gives, with the clearest shortfall in **competent** (+0.07 of +0.49, error
0.135 vs 0.128). Individual identification looks worth little outside competent; the bank-selected rung tests that.
Caveat: the fair oracle's copies reproduce the true competent players' recorded actions only 80% of the time
(state that changes within a hand), so "exact program" is approximate there.

## Reruns with the start-of-hand fix (added 06:15 UTC; arms fair2 / pop2, 50 blocks, payout AIVAT vs L1.1)

| Field | fair (frozen) | **fair2** | pop (frozen) | **pop2** | fair2 - pop2 |
|---|---|---|---|---|---|
| weak_beginner | +0.376 | **+0.247 [+0.162, +0.333]** | -0.047 | **-0.040 [-0.152, +0.072]** | +0.288 [+0.192, +0.383] |
| weak_mixed | +0.233 | +0.198 | +0.125 | +0.077 | +0.121 [+0.001, +0.241] |
| deceptive | +0.287 | +0.287 (identical) | +0.312 | +0.247 | +0.040 [-0.079, +0.159] |

- The leak was real: seeing the beginner's drawn mode was worth +0.13 [+0.04, +0.22] in that field (fair - fair2).
  Corrected fair, Level 1 pooling (t1 reported apart): ~+0.275 (was +0.288).
- pop2's same-state equity on beginners improves (bias +0.13 -> +0.07, error 0.229 -> 0.182, bits -0.82 -> +1.32),
  close to fair2's error (0.175), yet payout stays at -0.04 vs fair2's +0.25. UNEXPLAINED so far. Suspect: the two
  average the beginner's 18 random mode x bet-size combinations differently (pop2: 6 draws shared by all hands;
  fair2: separate draws per hand class), and bet size is part of the matched action. To check with a direct
  same-decision comparison before reading the beginner field as "identity matters".
- Pooled with the fixes (point estimates, Level 1 pooling): pop ~+0.227 vs fair ~+0.275 = ~0.82 of fair. Excluding
  the beginner field: ~0.90.

### Same-decision check of the beginner gap (dev seed 386, 24 tournaments, 203 decisions; research/w4_dual_check.py)

Driving with fair2 and computing pop2 on the identical states: equity error 0.169 (fair2) vs 0.167 (pop2), bias
+0.021 vs +0.031, mean |difference| 0.083; the call/fold side of the price flips in 22 of 203 decisions, fair2 right
in 13, pop2 in 9, chip value of the calls equal (-2,345 vs -2,416). So at the same states the two beliefs are about
equally good against beginners; the +0.29 payout gap on 9970 is not explained by belief quality there. Open: either
the gap depends on which states each arm reaches (trajectory effect), or 24 dev tournaments are too few to see it.
Not read as evidence that identity matters until a paired dev payout check settles it.
