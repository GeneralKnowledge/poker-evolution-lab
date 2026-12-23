# O2: the fixed-mixture observer as L1.1's equity input — result

Pre-registration: `experiments/o2_observer_equity_prereg.md`, frozen at c9f252c before the run. User go for the
80-block run 22 Dec 14:24. Confirmation seed 9942, 80 blocks x 6 rotations x 8 evaluation populations = 3,840
paired tournaments; slot 0 = O2 in one arm and L1.1 in the other, everything else identical. Rules applied by
`o2eval.decide` (`results/p7/o2/o2eval_9942.json`). Nothing was tuned. L1.1 unchanged; nothing is promoted.

## Verdict (mechanical): NOT ACCEPTED: P1 improves, but P4 fails at expensive prices

| Rule | Result | Pass |
|---|---|---|
| P1 payout, O2 − L1.1, pooled | **+0.060 [+0.011, +0.111]** → "improves" | yes |
| P2 no population significantly worse | none | yes |
| P4 calls facing `style:tight` aggressors, bb per tournament | +0.07 [−0.11, +0.24] | yes |
| P4 calls at a price of 0.40 or more, bb per tournament | **−0.15 [−0.30, −0.006]** | **no** |

The P4 rule had no size threshold: any reliably negative value fails it. The harm is small in chips (0.15 bb per
tournament against a +5.8 bb overall gain), but it is in exactly the stratum where O1 nearly failed, it was
pre-registered for that reason, and the verdict stands as written.

## Results

Per population (payout return O2 − L1.1, 480 paired tournaments each; chips in bb per tournament):

| population | payout diff [95% CI] | chips diff [95% CI] |
|---|---|---|
| ref5_cand | +0.076 [−0.074, +0.210] | +4.3 [−1.9, +9.4] |
| lab_default | **+0.160 [+0.026, +0.283]** | +8.8 [+3.0, +14.5] |
| mixed_competent | **+0.165 [+0.021, +0.296]** | +10.3 [+4.5, +16.2] |
| competent_lunatic | +0.064 [−0.071, +0.210] | +4.6 [−2.3, +12.0] |
| personalities | +0.031 [−0.104, +0.156] | +6.6 [+0.9, +12.6] |
| overlapping | −0.034 [−0.165, +0.108] | +2.8 [−3.9, +10.1] |
| changing | +0.046 [−0.090, +0.193] | +5.3 [−0.3, +10.8] |
| changing_fixed | −0.031 [−0.176, +0.113] | +3.6 [−2.2, +9.3] |
| **pooled** | **+0.060 [+0.011, +0.111]** | **+5.8 [+3.8, +8.0]** |

By stage, chips come mostly from the early stage (+1.0 to +4.9 bb per tournament) and the late stage (+1.7 to +4.5 in six
populations, about zero in overlapping and changing_fixed); heads-up and middle stages are close to zero.

**All-in calls (the diagnosed failure; reported, not gated)**, pooled, per tournament, O2 vs L1.1:

| | O2 | L1.1 | diff [95% CI] |
|---|---|---|---|
| facing all-in spots | 2.94 | 2.80 | +0.14 [+0.04, +0.24] |
| calls | 1.47 | 1.40 | +0.07 [+0.02, +0.12] |
| summed true chip EV of those calls, bb | 12.3 | 7.6 | **+4.7 [+3.3, +6.2]** |
| calls below the chip price | 0.61 | 0.63 | −0.02 [−0.05, +0.01] |
| bb those bad calls cost | −5.6 | −6.1 | +0.56 [+0.12, +0.99] |
| folds that should have called | 0.21 | 0.24 | −0.04 [−0.06, −0.01] |

O2's all-in calls are worth more in chips against the actual hands, and it misses fewer good calls, but it does not
make fewer bad all-in calls: about 0.6 per tournament remain in both arms. That matches O1: the observer leaves the
all-in optimism nearly unchanged, so O2 is not the all-in-call fix. That remains O3's target.

**Expensive prices.** At a price of 0.40 or more O2 made 312 calls (mean true value −0.26 bb, 55% below the chip
price) against L1.1's 249 calls (+2.05 bb, 47% below). O2 calls more often when calling is expensive, and those calls
are worse. This is consistent with O1, where the observer's equity was more optimistic than L1.1's at high prices.

**Compute.** O2's arm took 1,742 s against L1.1's 678 s for the same tournaments (2.6x), almost all of it the
observer's per-action update in pure Python.

## What this shows and does not show
- Using the fixed-mixture observer as the equity input **raises payout return in self-play by about 0.06 buy-ins per
  tournament** (pooled; significant in two of eight populations on their own), mostly through better calls facing
  bets, early and late. It is a real decision-level effect of the better holding read, with nothing else changed.
- It **fails the pre-registered no-harm rule** at expensive prices. Under the rule as written O2 is not accepted.
- It does **not** fix the all-in calling problem (bad all-in calls unchanged), as expected from O1.
- Self-play populations only; chips are not ICM; no held-out or human opponents. Not a promotion in any case.

Data: `results/p7/o2/` (compare tables, run metadata and the evaluation JSON for 9942; dev-303 screen). Full records
(197 MB) are kept outside the repository.
