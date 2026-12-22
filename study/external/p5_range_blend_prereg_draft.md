# P5-RB1: confidence-weighted range blend — WITHDRAWN 22 Dec (see p5_action_limit_prereg_draft.md)

Status: **DRAFT, not frozen, nothing run.** Written 22 Dec 2026 in the external-projects study at the user's request
(17:26Z: "a short P5 preregistration that explicitly separates range confidence, strategy safety and measured playing
strength"). P5 belongs to the playing-strength programme; the poker lab thread owns the build and the run. This file
freezes only after (a) the user approves it, (b) the multi-level ABR capacity check exists, and (c) the Leduc frontier
result below is in. "Safe exploitation" is not claimed anywhere: this candidate is a range blend, and any safety
statement must come from gate S, not from DBR's name.

## The one change
Parent **L1.1** (`e1b_hu_sc`, fingerprint `7e94fcad…`, frozen). Wherever L1.1 computes equity against a modelled
opponent range, P5-RB1 uses

    R_mix = c * R_observer + (1 - c) * R_L1.1,      c = p_max * n / (s + n) * k(price)

- `R_observer`: the accepted fixed-mixture range observer (range v3, 8fe887c), frozen; per-player trust weights off.
- `n`: that opponent's observed actions in the decision's situation class (street x facing-bet x price bucket).
- `k(price)` = 1 below a price of 0.40 and `k_hi` at 0.40 or more (`k_hi` <= 1, chosen on dev).
- Everything else is L1.1's code path: equity draws, thresholds, ICM utilities, sizing, opening ranges, shove response.
- Trait v2 and change v2 observers: logging only, frozen at 8e37c57 / c5fb515. No observer is retrained or retuned
  during the experiment; an observer change means a new candidate id.
- Free parameters `p_max`, `s`, `k_hi`: chosen on dev seeds only (proposed 400-409), then fixed in this file.
  With `c = 0` the candidate must be bit-identical to L1.1 (test before any run).

## Three questions, reported separately (no result stands in for another)

**R. Range confidence (observer layer; reported, gates only as a sanity check).** Log loss and 80%/95% coverage of
`R_mix` against revealed holdings, versus `R_L1.1` and `R_observer`, under four model conditions: accurate (the
populations the observer was validated on), miscalibrated (observer fed a deliberately shifted prior), sparse (first
20 hands per opponent only), adversarial (opponents that act against their range: `adv:` and `scn:` deceptive kinds).

**S. Strategy safety (gate; separate from strength).**
- S1 prerequisite (exact, small game): on Leduc, a best response to blended opponent models must not sit outside
  the restricted-Nash-response frontier by more than the result file shows as acceptable
  (`study/external/results/leduc_frontier.json`). If blending is clearly less safe than RNR at equal gain there,
  P5-RB1 is redesigned before any SNG run.
  **Result (22 Dec, 1000 CFR+ iterations): triggered.** With an accurate model, a 25% range blend already earns 97% of
  full best response's gain and is as exploitable (1.95 vs 2.40 chips/hand; equilibrium 0.0003); RNR earns 27% of the
  gain at 0.035 and 72% at 0.19. With a wrong model, every blend weight above 0 loses ~0.74/hand (as much as full
  trust) while RNR at p <= 0.25 loses nothing and at p = 0.5 loses 0.015. Shrinking the opponent MODEL gives no
  safety when the decision rule best-responds to it; safety came only from the strategy-level constraint. Caveat:
  Leduc, a pure best-response rule, one true and one wrong opponent; L1.1's margins and thresholds may damp this, which
  only S2 can show.
- S2 SNG exploiter table (`research/exploiter_sng.py`): exploiter edge against P5-RB1 minus against L1.1, every
  exploiter's upper bound < +10 bb/100-equivalent and pooled payout cost upper bound < 0.02 buy-ins.
- S3 ABR, reported with the capacity check's recovery fraction beside it; never read as "safe" on its own.
- S4 threshold sensitivity: share of decisions whose action flips when `R_mix` is perturbed within its own
  uncertainty, near ICM thresholds versus elsewhere, P5-RB1 versus L1.1 (reported).

**P. Playing strength (gate).** Paired SNG payout versus L1.1 under the existing confirmation protocol: the nine
Level 1 fields, 600 blocks per field, fresh confirmation seeds (next free: 9916 or later, agreed with the poker lab
thread). Improves: pooled lower bound > 0; non-inferior: pooled lower bound > -0.02 and every field > -0.05.

**H. No harm (hard gate, never averaged).** Summed true chip EV of calls at a price of 0.40 or more, per tournament,
P5-RB1 − L1.1: upper bound must not be < 0, pooled AND in every population where O2 failed. A gain elsewhere cannot
compensate.

## Verdict
P improves + H + S2 + S1 passed → improvement candidate (no promotion; user decides). P non-inferior + H + S → no
demonstrated gain. Anything else → not accepted, recorded as negative. R is always reported, whatever the verdict.

## What this cannot show
Self-play populations only, not humans. Chip EV against actual holdings is not ICM value; payout carries the tournament
truth. S2/S3 are lower bounds on exploitability; S1 is exact only for Leduc.
