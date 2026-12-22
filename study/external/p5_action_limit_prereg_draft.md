# P5-AL1: confidence-limited action change — pre-registration DRAFT (v2)

Status: **DRAFT, not frozen, nothing run.** v1 (a confidence-weighted range blend, P5-RB1,
`p5_range_blend_prereg_draft.md`) was withdrawn on 22 Dec. The exact Leduc frontier showed that blending the
opponent MODEL gives no safety when the decision rule best-responds to it. User decision 18:42Z: "Confidence limits
the action change": confidence caps how far the decision moves from L1.1's, as restricted Nash response (RNR) does.
P5 belongs to the playing-strength programme, and the poker lab thread owns the build and the run. This file freezes
only after the user approves it and the multi-level ABR capacity check exists.

User review 19:19Z: safe exploitation is priority 5, after the range model, balanced bet sizing and multi-street
action comparison, and it uses **PR 14 (Experiment D) as its baseline**; no new exploitation framework and no further
large external integration. So this draft is parked behind priorities 2-4 and reuses PR 14's agent, harness and
attacker.

## Baseline: PR 14 (Experiment D)
PR 14 played the robust router by default and switched to PPO s48 when a logistic gate on public opponent features
said the field was beatable. Strength +263 bb/100 [+226, +301] over the router was confirmed; the exploiter won
+74 [+43, +104] from it (router -3, s48 +367), so the frozen bound (< +100) was not demonstrated. Its report names
the leak: an attacker can look weak enough to switch s48 on, then punish s48. The gate is a deterministic switch on
features the opponent controls, the same shape as best-responding to a model, which the Leduc frontier below shows
has no safety.

The change here replaces that gate with a **hidden, feature-independent coin**: its weight depends only on how many
hands have been observed, never on what the opponent looks like, so an attacker cannot turn the exploit arm on.

## Stage A: the mechanism on PR 14's own harness (cash 6-max, first)
`bounded-coin`: router by default; at each hand start a hidden coin with probability `c = p_max * n / (s + n)` plays
s48 for the whole hand (n = hands observed at the table). Since s48's edge over the router under ABR3 is about +370,
the bound gives at most `p_max` x 370 extra; `p_max = 0.25` makes the bound ~ +93, under PR 14's +100.
Same strength tables and protocol as PR 14 (fresh confirmation seeds, agreed with the poker lab thread), same ABR3
attacker, init, budget and amendment-1 session length. Gates as PR 14: S1 (beats the router, no Holm-significant
table loss) and X1 (exploiter upper bound < +100), each CONFIRMED / NOT DEMONSTRATED; plus the comparison with PR 14:
strength given up and exploitability removed. Expected strength is lower than PR 14's (about `p_max` x s48's edge on
soft fields, versus PR 14's near-full switch); that trade is the point being measured.
Stage B (below) starts only if Stage A shows the bound holding in practice.

## Evidence that shaped it (Leduc, exact; `results/leduc_frontier.json`, `leduc_frontier.py`, `leduc_mix.py`)
Gain against the true opponent and exploitability, in chips per hand, averaged over both seats, after 1000 CFR+
iterations. Equilibrium is 0.0003 exploitable. Full best response gains 0.193 and is 2.40 exploitable.

| Family, weight | accurate model: gain / exploitability | wrong model: gain / exploitability |
|---|---|---|
| Range blend, 0.25 | 0.188 / 1.95 | -0.744 / 3.78 |
| Hand-level mixture, 0.25 | 0.048 / 0.51 | -0.186 / 0.67 |
| Hand-level mixture, 0.5 | 0.097 / 1.14 | -0.371 / 1.41 |
| RNR, 0.25 | 0.001 / 0.0004 | 0.000 / 0.0004 |
| RNR, 0.5 | 0.051 / 0.035 | -0.015 / 0.020 |
| RNR, 0.75 | 0.138 / 0.19 | -0.516 / 0.95 |

- The range blend has no safety.
- The hand-level mixture has a guaranteed bound, but its trade is poor: gain and risk both scale with the weight.
- RNR gets far more gain per unit of risk, but it needs a game we can solve.
- Caveats: this is Leduc, with pure best-response rules and one true and one wrong opponent.

## Stage B: candidate P5-AL1 in the SNG (the one change)
Parent **L1.1** (`e1b_hu_sc`, frozen). At the start of each hand, a hidden coin with probability `c` decides whether
the hero plays the whole hand with **O2's decision rule**. O2 uses the observer ranges as L1.1's equity input; it is
already built and frozen at `selfplay/candidates/o2.py`. Otherwise the hero plays the hand as L1.1, unchanged.

    c = p_max * n / (s + n),   n = observed hands of the least-observed opponent dealt in (fixed at hand start)

- **Why this form.** For any opponent strategy, value(P5-AL1) = c x value(O2) + (1 - c) x value(L1.1), hand by hand.
  So the extra exploitability over L1.1 is at most `p_max` times O2's. That bound comes from the decision rule at the
  strategy level, not from the range estimate.
- `p_max` and `s` are fixed on dev seeds (proposed 400-409) and written here before freezing. The proposal is
  `p_max <= 0.5`.
- Observers stay frozen: range v3 at 8fe887c; trait v2 at 8e37c57 and change v2 at c5fb515, both for logging only.
- Tests before any run: with `c = 0` the candidate must be bit-identical to L1.1, and with `c = 1` to O2.
- The coin and `c` are logged for every hand.

## Three questions, reported separately
**R. Range confidence (reported).** O1 already answered this for the fixed-mixture observer. It is reported again
here only as a drift check: log loss and coverage on the hands where the coin chose O2, against L1.1's ranges.

**S. Strategy safety (gate).**
- **S1, the bound.** Measure O2's own exploiter edge once, with the SNG exploiter table
  (`research/exploiter_sng.py`) and ABR. The bound for P5-AL1 is `p_max` times O2's edge over L1.1. Report both, and
  put the ABR capacity check's recovery fraction beside every ABR number.
- **S2, measured.** P5-AL1's exploiter edge minus L1.1's. Every exploiter's upper bound must sit below a threshold
  agreed with the poker lab thread before freezing.

**P. Playing strength (gate).** Paired SNG payout against L1.1 under the existing confirmation protocol: the Level 1
fields, with fresh confirmation seeds from 9916 on, agreed with the poker lab thread.
- Improves: the pooled lower bound is above 0.
- Non-inferior: the pooled lower bound is above -0.02, and no field is below -0.05.
- **Power warning.** O2 gained +0.060 buy-ins, so with `p_max = 0.5` the expected gain is at most about +0.03. The
  run is sized for that before freezing. If no affordable run can detect it, this file says so, and P5-AL1 is judged
  on non-inferiority only.

**H. No harm (hard gate, never averaged).** The measure is summed true chip EV of calls at a price of 0.40 or more,
P5-AL1 minus L1.1. Its upper bound must not be below 0, both pooled **and on the O2-coin hands alone**. The second
test stops the dilution by `c` from hiding the harm O2 showed.

## Verdict
- P improves, with H and S passed: an improvement candidate. There is no promotion; the user decides.
- P non-inferior, with H and S passed: no demonstrated gain.
- Anything else: not accepted, and recorded as a negative result.
- R is always reported.

## Separate follow-on, not bundled: P5-RNR-HU
RNR where the game is solvable: heads-up push/fold with the existing exact solver (`claude/cfr-hu-pushfold`). Note
PR 23's heads-up short-stack CFR policy lost to the reference in eight of nine fields, so this is a safety layer on
L1.1's decisions, not a replacement policy. GTOpen stays an independent checker only. It gets its own id, preregistration and seeds, and starts only after
P5-AL1's verdict.

## What this cannot show
- Results come from self-play populations only, not humans.
- Chip EV against actual holdings is not ICM value. Payout carries the tournament truth.
- Exploiter edges are lower bounds. The S1 bound is only as good as O2's measured edge.
