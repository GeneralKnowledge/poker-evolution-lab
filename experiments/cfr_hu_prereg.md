# Experiment 1: heads-up preflop action expansion under a fixed check-down continuation model — pre-registration (CLOSED after dev screen: negative, no confirmation run; user 21 Dec 18:36)

Frozen Level 1 contract: https://claude.ai/artifact/77f2ZztjQXKND56jiuDMvf. Margins as frozen there.

## Scope (user, 21 December 18:04)

This is a preflop research experiment. Every line that reaches the flop is valued inside the solver as if
both players check the hand down (pot x equity). The solver therefore solves a restricted game, not full
heads-up poker. The check-down model can make limping, small raises and hands that need to see a flop look
better or worse than they are, and a min-raise has no post-flop continuation strategy at all. In the
tournament the post-flop play is E1-B+HU's, not the check-down. Conclusions are limited to: "under a fixed
check-down continuation model, adding action X to heads-up preflop play changed tournament results by Y".
A positive result is not evidence that the expanded strategy is better in full heads-up poker; it is the
reason to build a continuation-value model next (E1-B+HU rollouts or a separately validated model).

## Question

Two separate questions per stage (user, 21 December 16:11):
1. Does the solver solve its restricted game? (exploitability within that game; push/fold also checked
   against Miltersen & Soerensen 2007.) Reported, not a tournament gate.
2. Does playing its strategy improve tournament results? (this pre-registration)

## Arms (all identical except heads-up preflop at <= 20 bb effective)

| Arm | Spec | Heads-up preflop at <= 20 bb |
|---|---|---|
| A | `e1b_hu` | frozen Level 1 reference |
| B | `cfr_hu:pushfold` | push/fold solution (frozen control) |
| C1 | `cfr_hu:limp` | + button limp |
| C2 | `cfr_hu:minraise` | + button min-raise (big blind: fold or call only) |
| C3 | `cfr_hu:reshove` | + big blind reshove over the min-raise |

Everything else (deeper stacks, post-flop, off-tree bet sizes such as E1-B+HU's 2.5 bb open, lines the
stage does not contain) is played by the frozen reference; every fallback is counted by reason.
Flop-reaching lines are valued by a checkdown model inside the solver (declared limitation).

## Settings

1. Primary: six-player Sit & Go, the nine Level 1 fields, standard structure. Only the heads-up phase
   differs between arms.
2. Secondary: heads-up Sit & Go starting at fixed depths 6, 10, 15, 20 bb against e1b_hu, mathematical
   (E1-A) and the five Weak Player League profiles.

## Measures

Payout and chip EV separately (95% CIs, paired tournament blocks, same seeds, seat rotation), per field;
heads-up-phase chip EV in bb/100 by effective-stack band; by starting depth (setting 2); action frequencies
per tree node; fallback counts by reason; within-game exploitability per stage.

## Decision rules (frozen Level 1 margins)

- B replaces A for heads-up short-stack preflop if pooled payout (B - A) lower 95% bound > 0 and every
  field's lower bound > -0.05 buy-ins (non-inferiority).
- Each added action is adopted only if it beats the previous adopted stage the same way
  (C1 vs B, C2 vs C1 or B, C3 vs C2 ...). Otherwise the simpler stage stays.
- Chip EV per field and the safety slices (profile x band, profile x position; 10 bb/100) reported with
  Pass / Fail / Unresolved; slices with expected half-width above the margin are diagnostic-only.

## Out-of-game spots (decided before any run; counted per reason)

A candidate heads-up preflop decision is played by the solver only if it maps to a node of its stage's tree.
Otherwise the frozen reference plays it, and the reason is recorded:

| Reason | Definition |
|---|---|
| deep | effective stack (smaller of the two) above 20 bb |
| blinds | blinds or antes not the tree's (e.g. a big blind posted all-in for less) |
| after_fold | not used heads-up (kept for completeness) |
| off_tree_size | the opponent's raise is not a size the tree has (e.g. E1-B+HU's 2.5 bb open; no action translation in Experiment 1) |
| off_tree_line | the action sequence is not in the tree (e.g. a limp-raise in the limp stage) |
| state | a stack or bet the tree cannot represent |
| not_in_stage | the node exists in a later stage only |

Every report gives, per arm and field/depth, the share of heads-up preflop decisions played by the solver and by
each fallback reason, so a difference between arms can be traced to the decisions that differ. Arms differ
only in heads-up preflop decisions at <= 20 bb; everything else is the same frozen code.

## Requirement checklist (user, 21 December 18:04)

| Requirement | Where |
|---|---|
| Frozen push/fold control | arm B; pinned by tests/test_pushfold_regression.py (values at 3/5/8/10/15/20 bb, exploitability < 1e-5, staged tree reproduces it) |
| Identical starting states and deals | same seed, tournament index, seat rotation and decks for every arm |
| Tournament-level paired uncertainty | 95% CIs over blocks (tournament x all rotations), never hands |
| Results by stack depth | setting 2 depths; heads-up-phase chip EV by effective-stack band in setting 1 |
| Results by opponent population | all nine fields and seven heads-up opponents reported separately; pooled gain cannot hide a field loss (non-inferiority per field) |
| Solver / fallback counts | routing table above |
| Out-of-game spot definition | above |
| Check-down limitation | Scope section; repeated in every result |

## Stage attribution (user, 21 December 18:04)

Payout value is not additive across stages, so two separate records per tournament and arm:
1. Realised chips and decision counts by players left (6, 5, 4, 3, 2).
2. Estimated tournament equity (ICM, frozen payouts) at each stage boundary, i.e. at the first hand with
   k players left. In setting 1 the arms differ only heads-up, so the main quantity is equity entering heads-up
   (should be equal in distribution across arms: a check) vs final payout.

## Seeds and size

Development: dev seed 45, 100 blocks (may change code, not rules). Confirmation: seed 9905, 600 blocks per
field, nothing changed after it starts. Runs only after the 2A confirmation has finished.
