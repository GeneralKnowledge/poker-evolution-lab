# Belief ablation, richer likelihood and X2 counterfactual split (2026-12-24, read-only, L1.1 unchanged)

Follows the user's review of X1/X2. Arms and models fixed and fitted on dev, committed in 81973b7 before the held-out
look. The held-out part (seed 423 hands 10,000-19,999 + seed 420) had been used once before for the X1 arm A3, so
these comparisons are a second look at it, not a fresh test. Script `research/external/belief_ablation.py`; raw
`results/external/slumbot/ablation_{dev,holdout}.json`. No live hands, no seeds.

Slumbot's cards are revealed on every hand, folds included, so PIT here has no showdown selection; it is still only a
diagnostic. Primary = log loss of Slumbot's real hand; calibration = action reliability and equity calibration.

## X1: what the gain comes from (held-out)

Log loss of Slumbot's real hand, difference vs L1.1's scalar range (negative = better), 95% CI.

| Arm | What it tests | all (16,468) | after 1 call (2,977) | after 2+ calls (636) | PIT after 2+ |
|---|---|---|---|---|---|
| A0 scalar keep | frozen L1.1 | 0 | 0 | 0 | 0.673 |
| A1 hand-level prior, no updates | representation alone | -0.026 +/- 0.006 | -0.028 +/- 0.018 | +0.051 +/- 0.038 | 0.709 |
| A2 updates, made-hand only | action conditioning without board/potential features | -0.025 +/- 0.009 | -0.024 +/- 0.032 | -0.056 +/- 0.117 | 0.572 |
| A3 updates, potential-aware (general) | combined, generic likelihood | -0.076 +/- 0.007 | -0.189 +/- 0.022 | -0.386 +/- 0.067 | 0.573 |
| A4 = A3 without tremble | misspecification guard | -0.070 +/- 0.008 | -0.184 +/- 0.024 | -0.386 +/- 0.072 | 0.567 |
| A5 rich, Slumbot-fitted | opponent-specific likelihood | -0.102 +/- 0.007 | -0.260 +/- 0.022 | -0.557 +/- 0.055 | 0.537 |

- Representation alone does nothing after calls (A1). Action conditioning on the current made hand does almost nothing
  (A2). The gain needs a likelihood that knows draws and potential (A3); richer features fitted to Slumbot add a further
  -0.17 +/- 0.04 after 2+ calls (A5 vs A3).
- Tremble 0.05 changes little at slope 8 (A4 within 0.006 of A3): the generic model rarely zeroes a hand.
- A5's continue prediction on held-out Slumbot responses: log loss 0.400 vs 0.678 for the per-cell base rate (7,436
  responses); reliability bins predicted/actual 0.09/0.08, 0.29/0.26, 0.50/0.50, 0.70/0.71, 0.92/0.93.
- A5 is fitted to Slumbot's real responses; it says nothing about unfamiliar opponents. A1-A4 use only Slumbot's
  continue frequencies, which any opponent model can count.

## X2: river value bets, three parts kept apart (held-out, 627 bets)

| | A3 general | A5 Slumbot-fitted |
|---|---|---|
| (i) equity vs continuing hands, bets Slumbot continued (296): L1.1 stated 0.758, actual 0.465 | predicted 0.478 | predicted 0.426 |
| bets the arm would check instead | 271 (43%) | 394 (63%) |
| (ii) one-street counterfactual, bb/100 (95% CI) | +4.9 +/- 11.2 | +11.0 +/- 14.5 |
| (ii) model-expected value of the same flips, bb/100 | +5.5 | +24.6 |
| (iii) realised check-down, bb/100 (reported apart) | +7.4 +/- 11.0 | +12.8 +/- 14.2 |

(ii) uses Slumbot's real cards: after a button check the hand goes to showdown; after a big-blind check Slumbot bets
with a dev-fitted P(bet | hand) at its median size (half pot), and L1.1 calls iff its belief equity vs the betting
range beats the price. Button (exact): A3 +1.4 +/- 7.2, A5 +5.5 +/- 8.5; big blind: A3 +3.4 +/- 8.6, A5 +5.5 +/- 11.7.

- Immediate decision quality is fixed: the general belief's equity is within 0.013 of the truth; A5 is too pessimistic
  on the button (0.44 vs 0.57), so the richer model would over-check there.
- The chip value of changing the decision is positive in every cell and significant in none. A5's model expects four
  times more than the counterfactual estimate finds, so its confidence should not be trusted for sizing a candidate.

## Reading

X1 passes on the primary criterion, with the source of the gain identified. X2 passes on decision quality and is not
shown on chips; offline data cannot resolve it (each flip is a 50-200 bb pot). A live candidate would be the general
A3 belief, river only, heads-up only, with frequencies counted online, because A5 does not transfer.

## Addendum: model-assisted chip estimate rejected; candidate replay check

- `x2_model_assisted.py` integrates Slumbot's mixed response out with the A5 response model instead of using the one
  sample that happened. It gave +23.4 +/- 8.8 bb/100 held-out (dev +21.9 +/- 9.0). Rejected: at exactly those spots the
  model predicts Slumbot continues 51% of the time but it continued 45%, so the model under-values the bet line by
  8.6 +/- 5.3 bb per spot held-out (`x2_model_bias_check.py`). Well calibrated over all responses is not calibrated at
  the spots a rule selects. The realised estimate (+4.9 +/- 11.2) stands.
- Candidate `e1b_hu_rb` (`poker/agents/l1_riverbelief.py`, general belief, rates counted online, check-down EV rule)
  replayed through all 20,000 logged seed-423 hands: 48,543 of 49,061 decisions identical to L1.1; the other 518 are
  all belief checks (of 1,061 heads-up river value-bet spots, 49%). `results/external/slumbot/x3_replay_check_423.json`.
- Power: a 20,000-hand live run of the candidate is +/-26 bb/100 alone and about +/-37 against L1.1's earlier run, far
  wider than a 5-10 bb/100 effect.
