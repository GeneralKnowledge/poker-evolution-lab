# X1 + X2: hand-level beliefs about Slumbot (2026-12-24, read-only, L1.1 unchanged)

From the strong-bot source study (Slumbot2019 `vcfr.cpp` OppChoice, Sharingan `beliefs.rs`): replace L1.1's width + keep
range with one weight per hole pair, multiplied by P(action | hand) at each Slumbot action. Offline on PR 29's saved
replay; Slumbot's cards are revealed on every hand (folds too), so there is no showdown selection. No live hands, no
seeds used. Script `research/external/belief_x1x2.py`; params frozen on dev in abffb99 before the held-out run.

Split as in the river diagnosis: dev = seed 423 hands 0-9,999; held-out = seed 423 hands 10,000-19,999 + seed 420.

## What was fitted on dev (and what failed there)

- v1: likelihood on every Slumbot action, feature = made-hand percentile on the current board. Flat: held PIT after 2+
  calls at 0.68; steeper slopes made log loss worse.
- v2: same with a potential-aware feature (percentile on the completed board, averaged over run-outs). Still flat.
  Steep slopes push PIT the wrong way because Slumbot checks and leads with strong hands too: a monotone likelihood
  on passive actions removes the hands it really holds.
- v3 (frozen): v2's feature, likelihood only on Slumbot's responses to bets (call / raise / fold, the information L1.1's
  keep uses). P(continue | h) = sigmoid(8 (q_h - t)), t matched to Slumbot's observed continue rate for that street and
  bet-size bucket (0.45-0.50 against pot-size bets); tremble 0.05; same preflop prior and 5% floor as the L1.1 arm.
  Chosen from 8 arms by dev log loss (`belief_params.json`).

## X1 held-out: PASS

Where Slumbot's real hand sits in each range (PIT, 0.5 = calibrated) and log loss of its real hand.

| Slumbot calls before | n | PIT L1.1 | PIT belief | top quarter L1.1 / belief | log loss diff (belief - L1.1) |
|---|---|---|---|---|---|
| 0 | 12,855 | 0.444 | 0.439 | 0.22 / 0.21 | -0.035 +/- 0.007 |
| 1 | 2,977 | 0.588 | 0.527 | 0.34 / 0.27 | -0.189 +/- 0.022 |
| 2+ (all river) | 636 | 0.673 | 0.573 | 0.48 / 0.35 | -0.386 +/- 0.067 |

After calls the belief removes 60-70% of the distance from 0.5 but not all of it (0.57 after 2+ calls).

## X2 held-out: equity calibrated, chip gain not shown

L1.1's river value bets (627 held-out). Equity against the hands that continued, among bets Slumbot continued against
(`belief_calib.txt`):

| | n continued | L1.1 stated | belief predicted | actual |
|---|---|---|---|---|
| all | 296 | 0.758 | 0.478 | 0.465 |
| big blind | 181 | 0.753 | 0.463 | 0.398 |
| button | 115 | 0.765 | 0.500 | 0.570 |

Predicted continue rate 0.467 vs actual 0.472. The belief's conditional equity is off by 0.01 overall where L1.1's is
off by 0.29.

Decision rule (primary, fixed before held-out): bet only if EV(bet) > EV(check-down) under the belief. It would check
298 of 627 river value bets (48%). Realised effect, check-down with the real cards minus the real result:

| | bets checked | gain bb/100 (95% CI) | dev |
|---|---|---|---|
| all | 298 | +4.0 +/- 12.0 | +14.8 +/- 12.8 |
| big blind (assumes Slumbot checks behind) | 198 | +2.5 +/- 9.6 | +9.5 +/- 10.1 |
| button (exact) | 100 | +1.4 +/- 7.2 | +5.3 +/- 7.8 |

Secondary rule (equity vs continuing >= 0.5): +10.7 +/- 13.8 held-out. Positive in every cell, significant in none.
The pre-set bar (held-out gain > 0) is met on the point estimate only; 11,700 hands cannot resolve a river-only
change of this size, because each flipped bet is a 50-200 bb pot.

## Reading

- Hand-level conditioning on calls is the mechanism that transfers: it fixes most of L1.1's equity error at the
  decision that loses the money, with three fitted numbers and Slumbot's own call frequencies.
- Conditioning on checks and leads did not transfer: against a balanced bot a generic monotone likelihood is wrong.
  The external bots get those likelihoods from a strategy they trust; we have none for Slumbot.
- The money question needs live play: a river-only candidate (L1.1 + this belief + the EV rule) on Slumbot, plus a
  no-harm screen on the 9 Level 1 fields. Not started; needs a preregistration and the user's go.
