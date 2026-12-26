# T1-icm attribution stage 2: which part of T1 loses to weak tables (dev 440, 2026-12-26)

Thread "Rebuild the poker bot around T1-icm". Funnel stage 2 (controlled), plan `experiments/gate/t1_attr_stage2.json`.
Exploratory: one dev seed, 30 blocks x 6 rotations per field and arm, raw payout (no AIVAT scoring). Runtime 13 min
on 4 cores (planned 30).

Design: slot 0 = the arm, five seats = one Level 1 field (plus `t1`, five T1-icm copies), same deals and rotations
for every arm (W1 harness, `research/w1_play.py`). Arms: plain T1-icm; L1.1 (reference); and T1-icm with L1.1
deciding at one node (`poker/agents/t1_swap.py`, `t1swap:<node>`): `pre_all` every pre-flop decision (T1 keeps only
its post-flop play), `hu` every decision once heads-up, `weakshove` first-in all-ins with a bottom-50% hand.
Report: `research/t1_swap_report.py` -> `results/t1attr2/report_440.json`. Histories:
`/mnt/project-files/poker-t1/s2-440/`. Validity: all 50 runs finished; every swap arm diverged from plain T1-icm.

## Results (arm minus plain T1-icm, buy-ins/SNG, 95% interval over blocks)

| Field | L1.1 | T1 + L1.1 pre-flop | T1 + L1.1 heads-up | T1 without weak shoves |
|---|---|---|---|---|
| soft | +0.05 | -0.04 | -0.03 | -0.05 |
| competent | **-0.58** | -0.20 | 0.00 | +0.01 |
| deceptive | **+0.28** | +0.27 | +0.09 | 0.00 |
| weak station | **+0.35** | +0.02 | +0.08 | +0.08 |
| weak passive | **+0.34** | +0.03 | +0.09 | -0.02 |
| weak LAG | +0.04 | +0.09 | -0.08 | **-0.15** |
| weak fit-fold | **+0.55** | **+0.66** | +0.15 | +0.03 |
| weak beginner | -0.03 | +0.14 | -0.02 | -0.08 |
| weak mixed | +0.11 | +0.16 | +0.14 | +0.10 |
| five T1-icm | **-0.23** | -0.13 | **+0.18** | +0.15 |
| **Pooled Level 1** | **+0.123 [+0.034, +0.212]** | **+0.125 [+0.041, +0.209]** | +0.047 [-0.000, +0.094] | -0.008 [-0.053, +0.037] |

Bold = interval excludes 0. Chips pooled: L1.1 +0.7, pre-flop swap -4.0, heads-up +0.5, weak shoves -1.3 bb/SNG.

## Reading

- T1-icm is behind L1.1 in the Level 1 fields here too (pooled +0.12 for L1.1; W1 381 had +0.05). Fit-fold,
  station, passive and deceptive tables carry it; competent and the T1 table go the other way.
- **T1's pre-flop play is what loses to the weak tables.** Giving T1 L1.1's pre-flop decisions recovers the whole
  pooled gap (+0.125 vs +0.123), more than all of it against fit-fold (+0.66), and costs much less than L1.1
  against competent (-0.20 vs -0.58) and the T1 table (-0.13 vs -0.23). T1's post-flop play is at least as good as
  L1.1's in these fields.
- Heads-up: L1.1 there is worth about +0.05 pooled (borderline) and +0.18 at the T1 table. Small.
- The weak-hand first-in shoves are not the problem: removing them changes nothing pooled and costs 0.15 against
  weak LAG. This agrees with stage 1.
- Scaling condition met for `pre_all` (pooled >= 0.05; fit-fold >= 0.15). Not for the other two.

## Next (stage 3, needs go; ~45-60 min)

Split the pre-flop node to find which T1 pre-flop decisions lose: first in (open size/shove/limp/fold), facing a
limp, facing a raise (call/3-bet/shove), blinds defence, by stack band and players left; run on a second dev seed
(441) with AIVAT scoring. The result names what the first T2 descendant must change (or whether a T1-post-flop +
fixed pre-flop hybrid is the right starting point).
