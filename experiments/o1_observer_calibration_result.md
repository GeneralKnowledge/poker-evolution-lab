# O1 (read-only): L1.1's ranges vs the fixed-mixture range observer — result

Pre-registration: `experiments/o1_observer_calibration_prereg.md`, frozen at c1acdf5 before the run. Confirmation
seed 9940, 40 blocks x 6 rotations = 240 SNGs per population, slot 0 = L1.1. Gates applied by
`python -m selfplay rangecal-decide` (`results/p7/o1/decide_9940.json`). Logging-only check: 200 of 200 checked
tournaments identical to a plain run. Nothing was tuned. No decision used the observer. L1.1 is unchanged.

This tests the **fixed-mixture** observer (prior weights). Arm A (per-player trust) is shown for reference only.

## Verdict (mechanical): all four gates pass → credible input for a separate decision candidate (O2)

Pooled over the four gated populations (mixed_competent, competent_lunatic, overlapping, changing): 9,878
decisions, 2,337 facing an all-in. F = observer, L = L1.1's own range; c = equity against the actual holdings.

| Gate | F − L [95% CI] | Pass |
|---|---|---|
| G1 holding log loss, pooled | −1.69 nats [−1.74, −1.64] | yes |
| G1 each population | −1.78 / −1.73 / −1.60 / −1.62, every upper bound < −1.5 | yes |
| G2 mean \|b − c\|, all decisions | −0.0065 [−0.0079, −0.0051] | yes |
| G3 mean \|b − c\|, facing all-in | −0.0124 [−0.0163, −0.0082] | yes |
| G4 no stratum harmed | none (two near misses, below) | yes |

## What the numbers say (read this before the verdict)

**The observer reads holdings much better.** Its 80% sets contain the actual hand 92% of the time against 58%
for L1.1's ranges (pooled), and log loss is 1.7 nats lower in every population, whether or not the aggressor's
type was in the observer's training population (cover 0.92 vs 0.57 on types it never saw).

**But it barely moves the all-in overestimate, which was the P7 finding.** Facing an all-in, L1.1's ranges
overestimate equity by +0.096 [0.085, 0.108]; the observer's by +0.093 [0.083, 0.103]. Calibration facing all-in
(binned by modelled equity, observer F): 0.5 → actual 0.36, 0.6 → 0.52, 0.7 → 0.63 (L1.1's ranges: 0.5 → 0.31,
0.6 → 0.32, 0.7 → 0.50). Better, still optimistic. The gain in G3 is real but small (0.012 of absolute error).

By street, facing all-in, bias L → F: pre-flop −0.046 → +0.020, flop +0.144 → +0.134, **turn +0.182 → +0.115**,
river +0.152 → +0.119. The turn is where the observer helps most; on the flop it changes almost nothing.

**Pre-flop the bias flips sign.** L1.1 underestimates pre-flop (−0.034 when facing a bet); the observer slightly
overestimates (+0.010) with lower absolute error. Pooled over everything, L1.1's near-zero overall bias (+0.002)
was pre-flop underestimation cancelling post-flop overestimation; the observer's overall bias is +0.032. This is
the user's point that a single global narrowing would be wrong: the two models err in different directions on
different streets.

**Near misses on G4** (would fail a slightly stricter rule): against `style:tight` aggressors F − L = +0.0099
[+0.002, +0.017] and at prices of 0.40 or more +0.0093 [+0.003, +0.016]; on turn bets (not all-in) +0.0105
[−0.003, +0.023]. The observer is somewhat worse against tight players and at expensive prices.

**Dev vs confirmation.** On dev seed 302 (10 blocks) G3 and G4 failed; with four times the data on 9940 they pass.
The all-in effect is small enough that its sign is stable but its significance needs this many tournaments.

`mirror` (reported, not gated, n = 3,071): the same pattern; log loss −1.83 nats, all-in bias +0.112 → +0.102.

## Record (agreed with the user 22 Dec 13:54)

- Two things are now separate: **recovering a player's likely holdings** (much improved) and **estimating equity
  against an all-in range** (the decision-critical error, essentially unchanged).
- The all-in **signed bias** changes by only 0.003 (+0.096 → +0.093). The pre-registered G3 measured **absolute**
  equity error, which improves by 0.0124 [0.008, 0.016]. So O1 detected a real improvement, but it is small relative
  to the remaining optimism. Passing G3 does not mean the all-in problem is solved.
- The street pattern (pre-flop sign flip, flop little change, turn the clearest gain, river still well over) argues
  against any global range adjustment.
- Wording: the fixed-mixture observer is a validated, better-calibrated **holding/range input** in the tested
  simulator populations. It is not yet a validated replacement for L1.1's complete opponent model, and no
  tournament-strength gain has been demonstrated.
- Next: **O2** (observer ranges feed L1.1's equity, nothing else changes, no shove-aware logic) and, separately,
  **O3** (shove- and size-aware opponent likelihoods for the remaining all-in bias).

## What this justifies, and what it does not

- It justifies **O2**: a decision candidate that feeds the fixed-mixture observer's ranges into L1.1's equity, with
  everything else frozen, its own pre-registration and fresh seeds, judged on payout return and chip EV per
  population and stage, and on whether the all-in calls it was meant to fix actually improve.
- It does **not** show that O2 would fix the all-in calling problem. The observer leaves most of the all-in
  overestimate in place (about 0.09). A likely reason (not tested): the observer's likelihoods see bet size only as a coarse price bucket (the top
  bucket is any call worth 40% or more of the pot including the call) and have no all-in flag, so a shove is
  pooled with ordinary large bets. A separate model change (all-in / size-aware likelihoods) would be its own experiment, kept apart from O2.
- It says nothing about tournament returns, ICM or chips.

Data: `results/p7/o1/` (per-population JSON and row files for 9940, the gate output, and the dev-302 check).
