# O2: the fixed-mixture observer as L1.1's equity input — pre-registration

Status: written 22 Dec, FROZEN at the commit that adds this file, before the confirmation run.
Candidate id **O2** (`o2`, `selfplay/candidates/o2.py`). User go 22 Dec 13:54: "proceed with O2, while keeping O3 as
a separate follow-on experiment ... don't quietly let O2 acquire shove-aware logic".

## The one change
Parent L1.1 (`e1b_hu_sc`, frozen; `code_sha256` recorded by the run). Wherever L1.1 computes equity against its
modelled opponent ranges (pre-flop facing a raise, post-flop, the stack-aware shove response), O2 computes it against
the fixed-mixture range observer's ranges for the same opponents (validated as a holding/range input by O1,
`experiments/o1_observer_calibration_result.md`; prior weights fixed, per-player trust not used). Everything else is
L1.1's code path: the same number of equity draws, every threshold and margin, ICM utilities, sizing, opening
ranges, the shove-response rule and trigger. **No shove-aware or size-aware logic** (that is O3). If the observer has
no range for an opponent, L1.1's own range is used for that call and counted. Importing O2 leaves every other agent
bit-identical (test `test_o2_changes_only_its_own_equity`).

O2 is not presented as the all-in-call fix: O1 showed the observer leaves the all-in equity bias almost unchanged.

## Dev screen (seed 303, 10 blocks per population; exploratory, not evidence)
Run once to check the harness; nothing was tuned (there is nothing to tune). Pooled over the eight evaluation
populations (480 paired tournaments): payout +0.09 [−0.03, +0.21]; chips +8.6 bb per tournament [+3.8, +13.4];
all-in calls +0.15 per tournament, of which +0.09 are calls below the chip price; summed true chip EV of all-in
calls +4.0 bb per tournament [+0.6, +7.7]. O2 takes about 2.5x the reference's time per tournament.

## Confirmation run
Seed **9942** (confirmation set; fresh; 9940 was O1 and 9941 stays held back). 80 blocks x 6 rotations = 480 paired
tournaments per population, slot 0 = O2 in one arm and L1.1 in the other, everything else identical:

    python -m selfplay compare --candidate o2 --seed 9942 --blocks 80 --confirm --out results/p7/o2/cmp_9942
    python -m selfplay o2eval results/p7/o2/cmp_9942 --out results/p7/o2/o2eval_9942.json

Populations: all eight evaluation populations (`ref5_cand`, `lab_default`, `mixed_competent`, `competent_lunatic`,
`personalities`, `overlapping`, `changing`, `changing_fixed`). The adversarial `exploiters` population is not run
here; if wanted it is a separate stress test and never strength evidence.

## Rules (applied by `o2eval.decide`, committed with this file; 95% bootstrap over blocks, paired)
- **P1 strength (primary).** Payout return, O2 − L1.1, pooled over the eight populations:
  *improves* if the lower bound > 0; *non-inferior* if the lower bound > −0.03; otherwise *not shown non-inferior*.
- **P2 no population worse.** No population with payout upper bound < 0.
- **P3 the diagnosed failure (reported, not gated).** Facing an all-in: spots, calls, summed true chip EV of calls,
  calls below the chip price (count and bb), missed good calls among folds; per tournament, O2 − L1.1.
- **P4 no harm where O1 nearly failed.** Summed true chip EV of calls facing a `style:tight` aggressor, and of calls
  at a price of 0.40 or more, per tournament: neither with an upper bound < 0 (pooled).

Verdict: P1 *improves* with P2 and P4 → **improvement candidate** (no promotion: a frozen Level-1 gate on held-out
seeds and the user's decision would still be needed). P1 *non-inferior* with P2 and P4 → **non-inferior, no
demonstrated gain**. Anything else → **not accepted**.

Also reported per population: chip result (bb per tournament), chips by stage, compute time per arm, strata of calls
by street, price, opponents and aggressor type (descriptive, unpaired).

## What this cannot show
Chip EV against actual holdings is not ICM value; payout carries the tournament truth. Self-play populations only,
not held-out or human opponents. Calls are compared between arms in aggregate per tournament; the two arms' hands
diverge after the first changed decision.
