# P0 decision-loss audit of L1.1, dev seed 99 (diagnostic)

Status: **diagnostic, one dev seed**. Nothing here changes L1.1 (`e1b_hu_sc`, frozen). Every number is a lead for a
separate, preregistered candidate, not evidence of a strength gain.

Code: `research/p0_loss_map.py` (run, report), `research/p0_group_ci.py`, `research/p0_allin_margin.py`.
Results: `results/p0/loss_map_99.json`, `ci99.json`, `allin_margin99.json`. Per-decision rows (10,316):
`/mnt/project-files/poker-p0/run99.jsonl.gz`.

## Method

- Real six-player SNGs, L1.1 in slot 0 against 11 fields: the nine Level 1 fields plus `adv_mixed` and `adv_deceivers`
  (M5 dev fields). 6 blocks x 6 rotations per field = 387 SNGs (some rotations of a field share a block). Half of
  L1.1's hands analysed; inside them every decision except plain preflop folds (kept at 20%); weights undo both.
- Each analysed decision: the legal distinct alternatives (fold, check/call, min / half-pot / pot raise or 2.5 / 3.5 bb
  opens, all-in, and the exact chosen size). Each valued by **32 counterfactual rollouts** of the rest of the hand: all
  agents deep-copied at hand start, the recorded actions replayed up to the decision, the alternative forced, then
  every agent (L1.1 included) plays its own policy. Actual hole cards kept, board dealt so far kept, rest redrawn; common
  random numbers across alternatives. Value = chips and **prize equity at the end of the hand** (ICM of survivors, busted
  players paid their place; buy-ins).
- Check: the rollout value of the action actually taken vs the hand's real result (first decision of each hand):
  +1.4 bb (SE 0.8), no detectable bias.
- **Headline measure = group policy-change gain.** Within a group defined by information-state features only (decision
  type x action L1.1 chose), "always play X instead" is a fixed counterfactual policy, and its mean advantage measured
  with the actual cards is unbiased. Best X picked on half the SNGs and scored on the other half (cross-fitted); 95%
  cluster-bootstrap intervals over SNGs. Gains are buy-ins per SNG (ICM, end of hand).
- Per-decision "best alternative" regret uses the actual cards to choose, so it is only a **clairvoyant ceiling**
  (2.47 buy-ins per SNG here, i.e. mostly card luck); it is not used to rank.
- Error source: equity decomposition from the receipts (a stated, b same ranges at 2,000 draws, c true vs actual
  holdings), as in PR 27's `investigate/equity.py`.

## Ranked leads (switch the whole group; ICM buy-ins per SNG, 95% CI; chips in bb per SNG)

| # | group (L1.1 chose) | switch to | ICM gain | chips | fields negative | likely source |
|---|---|---|---|---|---|---|
| 1 | first-in, folded | open small | **+0.124 [0.049, 0.202]** | +17.0 | competent -0.12, adv_mixed -0.11 | preflop range (too tight vs weak fields) |
| 2 | post-flop, bet big (pot) when checked to | all-in | **+0.108 [0.055, 0.159]** | +20.8 | none below -0.03 | value sizing (stations / passive call anything) |
| 3 | post-flop facing a bet, called | fold | +0.087 [0.004, 0.183] | **-5.3** [-12.0, +1.4] | soft -0.25, adv_deceivers -0.16, weak_mixed -0.08 | opponent model (b-c +0.04); ICM vs chips disagree |
| 4 | post-flop checked to, checked | bet small | +0.060 [0.020, 0.097] | +4.0 | soft, beginner, passive ~-0.06..-0.11 | missed value / thin bets |
| 5 | limped pot, checked | raise small | +0.021 [0.013, 0.031] | +1.5 | none | isolation raises |
| - | facing raise preflop, called | fold | -0.002 [-0.034, +0.031] | -6.4 | | no lead |
| - | preflop facing all-in (call or fold) | the other | **-0.012 / -0.016 (both CIs < 0)** | | | already correct (C3) |
| - | post-flop facing all-in, called | fold | -0.108 [-0.178, -0.036] | -13.0 | | calls right on average |
| - | post-flop facing all-in, folded | call | -0.089 [-0.136, -0.044] | -3.0 | | folds right on average |

Groups overlap across streets of one hand (an early fold also removes later decisions), so the rows are not additive.
A whole-group switch is a crude policy ("open every hand L1.1 folds"); a real candidate would move only part of the
group, so these are directions, not sizes. ICM at the end of the hand is not final payout: in milestone 5 the generic
grid misranked F1, while field-based end-of-hand ICM ranked it correctly. Every lead needs a payout screen on fields.

## All-in range correction (the planned P1)

Equities facing all-in: preflop a 0.34 / c 0.30 (b-c +0.004); post-flop a 0.45 / c 0.34 (b-c **+0.116**), the same
overestimate PR 27 found. Decision value by L1.1's stated margin (post-flop all-ins):

| stated equity - required | n | called | stated | true | required | folding instead (ICM/SNG) |
|---|---|---|---|---|---|---|
| 0.05-0.10 | 16 | 7 | 0.27 | 0.19 | 0.20 | +0.011 [-0.002, +0.025] |
| 0.10-0.20 | 29 | 20 | 0.36 | 0.18 | 0.21 | +0.019 [+0.000, +0.039] |
| >= 0.20 | 124 | 122 | 0.64 | 0.45 | 0.17 | -0.122 (calls are right) |

So the range model is clearly too wide for post-flop shovers, but the calls it would change are rare (~0.07 per SNG)
and the **ceiling of a perfect correction is about +0.03 buy-ins per SNG**, below the Level 1 pooled margin (0.02) plus
its noise at feasible sample sizes. Preflop all-in decisions show no gain either way.

## Limits

One dev seed; wide intervals; end-of-hand ICM; bot fields only; leads 1, 3, 4 change sign across fields (don't
optimise against one population); the receipt has no equity for first-in and checked-to decisions, so their error
source is inferred from the action, not decomposed.

## Replication on fresh dev seed 100 (same code, same settings, 387 SNGs, 10,3xx decisions)

| # | group | switch to | seed 99 ICM | **seed 100 ICM** | seed 100 chips | fields below -0.05 on 100 | verdict |
|---|---|---|---|---|---|---|---|
| 1 | first-in, folded | open small | +0.124 [0.049, 0.202] | **-0.027 [-0.150, +0.070]** | +6.2 | adv_deceivers, adv_mixed, competent, fitfold, lag | **does not replicate; dropped** |
| 2 | checked to, bet pot | all-in | +0.108 [0.055, 0.159] | **+0.132 [0.077, 0.181]** | +24.9 | none (min -0.016) | **replicates; robust across fields** |
| 3 | facing a post-flop bet, called | fold | +0.087 [0.004, 0.183] | **+0.142 [0.049, 0.232]** | -2.5 [-9.5, +3.8] | weak_lag -0.12 | replicates in ICM; chips disagree |
| 4 | checked to, checked | bet small | +0.060 [0.020, 0.097] | **+0.094 [0.053, 0.141]** | +5.4 | none (min -0.044) | replicates |
| 5 | limped pot, checked | raise small | +0.021 [0.013, 0.031] | **+0.039 [0.028, 0.054]** | +2.9 | none | replicates, small |
| - | preflop facing all-in | other action | both < 0 | both <= 0 | | | already correct |
| - | post-flop facing all-in, called / folded | other action | -0.108 / -0.089 | -0.101 / -0.051 | | | right on average |

Post-flop all-in calls at a stated margin of 0.05-0.20: folding them gains +0.011 (seed 100: 0.05-0.10 bin +0.009
[0.003, 0.016], 0.10-0.20 bin +0.002 [-0.027, +0.024]). The model overestimate is real (stated 0.36 vs true 0.22) but
the **decision value of correcting it is about +0.01 to +0.03 buy-ins per SNG**.

Seed 100 results: `results/p0/ci100.json`, `allin_margin100.json`; rows `/mnt/project-files/poker-p0/run100.jsonl.gz`.
