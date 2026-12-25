# W4: fair information oracle (dev seed 382, exploratory)

User decision 25 December 16:06Z: before any new inference architecture, measure how much of the +0.51 card-reveal
ceiling (W3 information oracle) can be recovered from what a player can observe, if every opponent's program were
known exactly. Diagnostic only: L1.1 frozen, nothing promoted, no response thresholds tuned.

## The oracle (`poker/agents/w4_fair.py`, `w4fair:post_facing`)

L1.1 with its decision rules unchanged. Only when it faces a post-flop bet (the node W1-W3 isolated), its equity
estimate is replaced by equity against a posterior over the live opponents' hands:

- **Prior:** every two-card combo not blocked by L1.1's cards or the board.
- **Likelihood:** P(the actions this opponent took this hand | candidate hand, its exact program). It is
  estimated by replaying a deep copy of the opponent's real agent object, taken at the start of the hand
  before it saw a card, through each of its recorded decisions this hand. Each replay gets the public
  observation it saw, with the candidate hand put in its place, and the legalised action is compared with
  the one it actually took. Raise sizes must match. Pre-flop steps use 4 replays per starting-hand class
  (pre-flop play depends only on ranks and suitedness). Post-flop steps use 2 replays per combo, continuing
  the class runs that still matched. Per step: p = match share x (1 - 0.05) + 0.05/3. The tremble keeps
  the opponent's own Monte Carlo noise from ruling hands out entirely.
- **Joint:** per-opponent posteriors combined by rejection sampling. Joint draws that share a card are
  rejected, which gives exactly prior(no overlap) x product of likelihoods. 400 joint draws, each with one
  board runout.

The user's five conditions:

| Condition | How it is met |
|---|---|
| Exact opponent programs | Deep copy of the real agent object (same class, configuration and learned statistics), not a model of it |
| No hidden information | Snapshot taken before the deal. Recorded observations have the hole cards removed. Every `random.Random` in a copy is reseeded from the oracle's own RNG. Only past actions are used. Checked by `tests/test_w4_fair_leaks.py`: no opponent's current hole cards appear anywhere in a snapshot or a record at any oracle decision (3 fields, passes). |
| Action likelihoods, not labels | Each candidate hand is replayed through the program. A bet is evidence only to the extent this program bets this hand. |
| Correct multiway inference | Joint posterior with card removal, by rejection |
| Frozen decision policy | Same L1.1 rules. Only the equity number at this node changes, as in the card-revealing oracle. |

Approximations (all named, none uses hidden information): Monte Carlo likelihoods (4 + 2 replays), the 0.05
tremble, class-level pre-flop replay, ties counted as half pots, and state learned from earlier hands is kept
as the real agent had it. Cost: 0.3-2 s per decision (competent field slowest), about 70 minutes for the run.

## Whole-tournament result (seed 382, 50 blocks x 10 fields, paired with the L1.1 and card-revealing arms)

Buy-ins per SNG minus L1.1, board+deal AIVAT (raw beside), `results/w4/fair_vs_l11_382.json`:

| Arm (decides at "facing a post-flop bet") | Pooled payout | Raw | Chips bb/SNG |
|---|---|---|---|
| L1.1 (its own beliefs) | 0 | 0 | 0 |
| T1-icm's policy instead (W3 swap) | +0.094 [+0.054, +0.133] | +0.096 | -2.0 |
| **Fair oracle: exact programs, hidden cards** | **+0.246 [+0.203, +0.289]** | +0.248 | **+11.8 [+9.4, +14.2]** |
| Card-revealing oracle (ceiling) | +0.512 [+0.468, +0.557] | +0.521 | +28.0 |

The fair oracle is positive in every field: competent +0.47, fit-fold +0.28, beginner +0.28, passive +0.27,
station +0.26, T1 table +0.19, deceptive +0.19, mixed +0.16, soft +0.14, LAG +0.09 (interval above zero in all
ten).

**Recoverable inference opportunity (fair - L1.1): +0.25, about 48% of the ceiling.** Unlike the response swap,
it gains chips as well as payout, so it does not come only from folding.
**Information that stays hidden even with exact programs (ceiling - fair): +0.27, about 52%.**
In the user's outcome table this is row 2: inference improves results substantially, but the fair oracle
stays well below +0.51, so both inference quality and genuinely hidden information matter.

## Same decision states (the fair arm's own decisions, `results/w4/fair_logs_382.txt`)

At each of the ~23,000 oracle decisions the log also holds L1.1's own equity estimate and the true-card equity.
The true-card equity is computed after the decision, with a separate RNG.

| Field | Decisions | Equity error L1.1 | Equity error fair | Bias L1.1 | Bias fair | Bits gained on the true hand | Real hand reproduces its actions |
|---|---|---|---|---|---|---|---|
| competent | 2,978 | 0.208 | 0.125 | +0.005 | +0.004 | 0.5 | 0.80 |
| deceptive | 2,003 | 0.180 | 0.134 | +0.033 | 0.000 | 2.1 | 0.86 |
| soft | 1,571 | 0.206 | 0.140 | +0.028 | +0.019 | 0.5 | 0.76 |
| weak station | 1,515 | 0.201 | 0.116 | **+0.155** | +0.035 | 1.5 | 0.89 |
| weak passive | 2,248 | 0.189 | 0.112 | **+0.132** | +0.021 | 2.1 | 0.88 |
| weak LAG | 3,135 | 0.210 | 0.186 | -0.028 | +0.007 | 0.9 | 0.84 |
| weak fit-fold | 2,782 | 0.183 | 0.128 | **+0.110** | +0.008 | 2.6 | 0.89 |
| weak beginner | 2,527 | 0.188 | 0.140 | +0.062 | +0.016 | 1.7 | 0.86 |
| weak mixed | 2,469 | 0.190 | 0.142 | +0.065 | +0.004 | 1.7 | 0.87 |
| T1 table | 1,733 | 0.221 | 0.113 | +0.012 | +0.016 | 2.2 | 0.94 |

By street (heads-up): flop error 0.181 -> 0.124, turn 0.231 -> 0.156, river 0.274 -> 0.185. L1.1's error grows
on every later street, and the fair posterior removes about a third of it on each one.

- Two different failures. Against passive, station and fit-fold players, L1.1 is **biased** (it thinks it is
  ahead by 0.11-0.16 more than it is), because these players bet only strong hands. The fair posterior removes
  the bias. Against competent and T1 players, L1.1 is **unbiased but imprecise** (error 0.21-0.22). Exact
  programs still cut that error by 40-50% and give the largest payout gain (competent +0.47).
- Bits on the true hand are lowest against random/soft, competent and LAG players. Their actions say little
  about their cards (random play, or wide and mixed betting). That is where the hidden-information gap
  is largest by construction.
- "Real hand reproduces its actions" (0.76-0.94) shows the programs are stochastic. Replaying the true hand
  repeats the recorded action in 76-94% of steps. This is why likelihoods need replays and a tremble rather
  than exact matching.

## Reading for W4

1. Inference is worth building: perfect knowledge of the opponents' programs recovers about half of the card-reveal
   ceiling, +0.25 buy-ins per SNG, 2.6x the best response-policy change, in every field, with chips.
2. Half of the ceiling cannot be reached from actions, even with exact programs. A system that claims more is
   overfitting or leaking.
3. A real system will not know the programs. The fair oracle is the target that learned inference (identify or learn
   the opponent's policy from its behaviour, the user's alien-programme questions) is measured against. Natural
   intermediate oracles: the program known only up to its population (pooled likelihood), or chosen from a
   bank (as in alien AX1).

Caveats: one dev seed; Monte Carlo likelihoods with a tremble chosen before the run, not tuned; the node is
fixed at facing a post-flop bet; opponents are our own programs, whose cards may be easier or harder to read than
human players'. Code at f29da9c; scoring and report: `research/w1_attr.py`, `research/w3_swap_report.py`,
`research/w4_fair_logs.py`.
