# T1-icm vs L1.1 (and T1-payout vs L1.1) attribution on instrument B, seed 9921

Diagnostic only: L1.1 stays frozen, nothing is promoted. Data: the B histories for the two pairs
(60 blocks x 6 rotations = 360 tournaments each, 3v3). Code: research/t1_attr.py (accounting),
research/t1_attr_cf.py (exact replay + counterfactual rollouts), research/t1_attr_policy.py (cross-fitted policy
gains). Results: results/t1attr/ (rows also in project files poker-crossplay/t1attr).

Units: "per seat" = B's unit, the opponent's payout per seat minus 1 buy-in (raw, no AIVAT), so the totals are
T1-icm +0.263 [+0.215, +0.313] and T1-payout +0.077 [+0.023, +0.132]. Chips per seat in bb.
Intervals: bootstrap over the 60 blocks.

## Correction to the RP4 wording

L1.1's heads-up button does not min-raise: it opens to 2.5 bb (726 of 987 heads-up button decisions against
T1-icm; folds 258; 1 all-in). RP4's projection only recorded "a raise smaller than all-in".

## 1. Accounting: where the payout and chips changed hands (not action values)

Each hand's change in every entrant's ICM equity, summed per team. The parts add up to the total exactly, but ICM
is only the valuation between hands, and observed hands include luck, so this says where the edge is collected,
not which decision caused it.

| Part of the tournament | T1-icm payout / seat | T1-icm chips / seat | T1-payout payout / seat | T1-payout chips / seat |
|---|---|---|---|---|
| Total | +0.263 | +7.30 | +0.077 | -1.07 |
| 3-6 left, no flop, no all-in call (blinds won uncontested) | +0.173 [+0.154, +0.191] | +3.69 | -0.003 | -0.60 |
| ...of which T1 shoved and everyone folded | +0.202 | +4.33 | +0.176 | +2.97 |
| ...of which L1.1 raised and won | -0.050 | -1.62 | -0.222 | -5.82 |
| 3-6 left, saw a flop | +0.091 | +3.38 | +0.104 | +0.20 |
| 3-6 left, all-in preflop (called) | -0.037 | -0.55 | -0.085 | -0.62 |
| Heads-up, L1.1 vs T1 | +0.054 [+0.028, +0.076] | +0.79 | +0.058 [+0.035, +0.081] | -0.05 |
| ...L1.1 on the button and opening | +0.031 | +0.51 | +0.016 | -0.12 |
| Heads-up, same team | -0.017 | 0 | +0.003 | 0 |

Heads-up is reached L1.1 vs T1 in 54% (T1-icm) and 64% (T1-payout) of tournaments.

- T1-icm's edge is collected mostly before heads-up (86% of the payout, 89% of the chips; heads-up against L1.1 adds 20% and same-team heads-up takes back 7%), above all in
  pots T1-icm wins by shoving with 3-6 players left while everyone folds.
- T1-payout's payout edge is mostly heads-up (75%), with no chip edge there. Before heads-up it wins as many
  shove pots, but gives them back to L1.1's raises and loses called all-ins. So the two questions are different
  ones, as you said.

Responses seen in the heads-up stage (exact frequencies):

| | T1-icm | T1-payout |
|---|---|---|
| T1 as button, 10-20 bb | all in 70%, raise 16%, fold 14% | all in 58%, fold 41% |
| T1 in the big blind vs L1.1's 2.5x open, 10-20 bb | all in 67%, call 15%, fold 16% | fold 71%, all in 21% |
| L1.1 big blind vs T1 all-in, 10-20 bb | calls 30% | calls 39% |

## 2. Counterfactuals (exact replay, digests identical to B; rollouts with common random numbers)

At each selected L1.1 decision, every alternative is played to the end of the hand from the real state, 16
runouts, all later actions by the agents' own policies. Values are chips and end-of-hand prize equity.
They are not observed outcomes. Gains are cross-fitted: the best alternative is picked per cell (players left x
depth band x hand-strength decile) on half the blocks and scored on the other half. A cell's rule uses only
what L1.1 can see.

| L1.1 decision | n (T1-icm) | best cell rule vs T1-icm: payout / seat | chips / seat | vs T1-payout: payout / seat | chips / seat |
|---|---|---|---|---|---|
| Heads-up button, any change | 987 | +0.002 [-0.003, +0.007] | +0.02 (n.s.) | +0.010 [+0.006, +0.014] | +0.27 [+0.16, +0.38] |
| Heads-up button, shove instead (where it helps) | 987 | +0.004 [-0.001, +0.010] | +0.05 (n.s.) | +0.005 [+0.000, +0.009] | +0.11 (n.s.) |
| Facing a T1 all-in, call/fold by cell (any players left) | 6,513 | +0.014 [+0.001, +0.027] | +1.16 [+0.06, +2.05] | +0.012 [+0.003, +0.021] | +0.79 [+0.43, +1.16] |
| First in, 3-6 left, <= 20 bb, any change | 5,467 | +0.141 [+0.117, +0.164] | +2.60 [+2.09, +3.13] | +0.116 [+0.080, +0.149] | +4.29 [+3.71, +4.84] |
| First in, shove instead (where it helps) | 5,467 | +0.110 [+0.081, +0.139] | +2.58 | +0.140 [+0.104, +0.173] | +4.12 |

Where the first-in gain sits: 4-6 players left, 10-20 bb (T1-icm +0.077 per seat, T1-payout +0.125). The
decisions that gain are L1.1's 2.5x opens: shoving those hands instead is worth +0.065 buy-ins per decision
against T1-icm (+0.025 against T1-payout). Shoving hands L1.1 folds is not, against T1-icm.

Answer to your question: **L1.1's heads-up button refusal to shove does not account for a material part of
T1-icm's edge.** Its best cross-fitted fix is worth about +0.004 per seat (under 2% of +0.263) and no chips.
Against T1-icm, L1.1's heads-up 2.5x open is close to its best option. The same refusal one stage earlier
does matter: opening 2.5x first in, 4-6 handed at 10-20 bb, instead of shoving. T1-icm then re-shoves (as in
heads-up), and the "T1 shoved, everyone folded" pots are the largest item in the accounting.

Against T1-payout the heads-up button matters more (+0.010 per seat, 13% of its +0.077, chips +0.27), and the
gain comes from opening more hands (L1.1 folds 27% of buttons while T1-payout folds 71% to a 2.5x open), not
from shoving.

## Limits (attached to every number above)

- End-of-hand values. Candidate F1 (first-in shove-or-fold when short, experiments/f1_dev.md) gained on
  end-of-hand ICM and then LOST tournament payout in all 9 Level 1 fields (-0.018 to -0.047). So the first-in
  numbers are where L1.1 leaves value against these two opponents in this 3v3 roster, not evidence that
  shoving more would help L1.1 elsewhere. The only test of the mechanism is a whole-tournament one.
- The accounting is a decomposition, not causation. The counterfactuals cover four decision types, not
  everything (post-flop play, L1.1's 3-bets, its play against other L1.1 seats are not replayed).
- 3v3 roster tables only. RP4's limits still apply: push/fold frontier, fixed blinds, abstracted Weak League
  button seat, no payout-RNR curve.
