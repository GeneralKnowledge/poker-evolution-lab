# Decision reliability: checker v2, reliability map, counterfactual replay (EXPLORATORY, dev seeds 434-436)

## Sanity checker v2 (poker/evaluation/sanity.py, receipts.py, labels.py; tests/test_sanity.py)
Five checks (legal, state, probability, decision, risk), explain-only, every issue carries the decision receipt.
Acceptance tests (all pass): 10 corrupted states + chip conservation caught; illegal actions caught; impossible
estimates (equity 1.3/-0.1/NaN, price 2.0, widths 0/1.5, non-distribution policy, mass on illegal actions) caught;
calls/folds that contradict the agent's own estimate flagged with the reason; thin calls inside the margin and bluffs
not flagged; reference features (PPO's equity vs random) never treated as beliefs; no errors on real decisions;
the same decision state replayed with different hidden cards gets an identical assessment while the outcome changes.
On 110K real decisions: 0 errors for all three agents; PPO s48 3.3 risk warnings per 1000 (raises leaving a stranded
remainder < 10% of the pot).

## Reliability map (research/reliability_map.py; reference estimator fitted on seed 434, evaluated on 435)
Labels are kept separate: decision quality (reference estimate from public info + own cards), outcome, hindsight,
strategic regret (one street, reference estimate).

E1-A calibration, believed equity minus equity against the hands actually held (facing a bet):
| table | preflop | flop | turn | river | belief >= 0.5 (realised - belief) |
|---|---|---|---|---|---|
| soft | -0.03 | -0.02 | +0.03 | +0.04 | about -0.1 |
| styles | -0.03 | +0.08 | +0.14 | +0.11 | -0.16 to -0.21 |
| adversarial | -0.02 | +0.07 | +0.16 | +0.13 | -0.19 to -0.25 |
| 5xE1-A | -0.02 | +0.09 | +0.13 | +0.14 | -0.15 to -0.22 |
E1-A's range estimate is calibrated preflop but over-optimistic post-flop by 8-16 points against competent
opponents, and worst exactly when it believes it is ahead: opponents who keep betting hold stronger hands than its
post-flop narrowing assumes. The router's E1-A decisions show the same pattern.

Calls the reference says to fold (and how hindsight judged them): E1-A 6-17% of calls; PPO s48 45% (soft), 36%
(adversarial), 14-15% (styles, 5xE1-A). Many calls hindsight calls bad are reasonable by the reference
(e.g. E1-A styles 237 vs 158), which is why hindsight is not used as a target.
Strategic regret (bb/100): PPO s48 folds 71 soft / 16-25 elsewhere (folds too much), E1-A calls 15-24 vs competent.

Post-flop bluffs (raise with reference equity < 0.35): PPO s48 3-9 per 100 hands; immediate fold-out 0.00-0.03 vs
weak tables (break-even ~0.48) and 0.46-0.51 vs competent ones (break-even ~0.37). Net per bluff hand: soft +14,
adversarial +6, styles +2.4, 5xE1-A -1.0 bb.

Router by constituent: E1-A choices carry most facing-bet regret (12-20 bb/100); blueprint choices are rarer in
facing spots but call against the reference far more often (56/121 soft, 98/380 styles).

## Counterfactual replay (research/counterfactual_replay.py, seed 436): vary ONLY the opponent-range input
Decision counterfactuals only (no outcome simulation). Base replay identical to the real decision in 100% of states.
- E1-A, ranges x0.5 / x1 / x2: action moves the right way or not at all in 95-98% of states (wrong way 0.5-1.6%),
  changes in 12-22%; but believed equity moves only about -3 / +2.5 points: its decisions respond correctly yet weakly
  to range width.
- PPO s48, tight vs loose opponent profile: P(continue facing a bet) .35-.41 -> .60, never the wrong way.
  Fold-to-bet .2 -> .7: P(bet) with low equity +0.17 to +0.24 (bluffs more vs folders); overall +0.04 to +0.08.
  So PPO s48 can use opponent information correctly; its opponent-dependent bluff results point at the opponent
  estimates it receives (or how fast they form), not at insensitivity of the policy.
