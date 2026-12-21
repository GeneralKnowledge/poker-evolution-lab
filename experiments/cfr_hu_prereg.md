# Heads-up short-stack CFR vs the Level 1 reference — pre-registration (DRAFT, not frozen)

Frozen Level 1 contract: https://claude.ai/artifact/77f2ZztjQXKND56jiuDMvf. Margins as frozen there.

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

## Seeds and size

Development: dev seed 45, 100 blocks (may change code, not rules). Confirmation: seed 9905, 600 blocks per
field, nothing changed after it starts. Runs only after the 2A confirmation has finished.
