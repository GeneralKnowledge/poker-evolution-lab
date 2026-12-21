# Experiment 1 (preflop action expansion under a fixed check-down continuation model) — dev screen, seed 45

Development screen only (dev seed 45, 100 blocks; user card 21 Dec 17:24 "Dev run only"). Exploratory: no
confirmation seed used. Results: results/cfr_hu_screen_45.json, results/cfr_hu_stages_45.json.
Scope: arms differ only in heads-up preflop decisions at <= 20 bb; flop lines valued by check-down in the solver.

## Six-player Sit & Go, payout vs A (E1-B+HU), buy-ins, mean of the nine fields

| Arm | mean diff | fields significantly worse | fields significantly better |
|---|---|---|---|
| B push/fold | -0.036 | 8 / 9 | 0 |
| C1 + limp | -0.028 | 5 | 0 |
| C2 + min-raise | -0.007 | 1 (weak_passive -0.018) | 0 |
| C3 + reshove | -0.028 | 6 | 0 |

C2 - C1 +0.020 (3 fields significantly better, none worse). C3 is C1 in practice: in the reshove game the
button min-raises 0% at these depths (check-down valuation makes the min-raise worthless once the big blind can
reshove), so C3 plays the limp tree.

Stage attribution: equity entering heads-up identical across arms in every field (check: arms differ only
heads-up); all of the difference is created heads-up (B - A heads-up chip result -1.0 to -1.8 bb per SNG on the
eight losing fields).

## Heads-up from fixed depth (200 tournaments per cell)

Push/fold B - A averages -0.11 (winner-take-all, return 0..2): losses largest vs weak:fitfold (-0.14 to -0.43),
weak:beginner, weak:passive/station at 10-20 bb. Against E1-A (mathematical) B is +0.10/+0.11 at 6/10 bb (n.s.).
C2 - A averages -0.035; significantly worse vs weak:beginner (15, 20 bb), weak:fitfold (20), weak:station (15);
better vs weak:passive and weak:lag at 6 bb.

## Coverage (six-player, heads-up preflop decisions of the candidate)

Solver played roughly half; fallback reasons: deep (> 20 bb) largest, off_tree_size (E1-B+HU-style 2-3 bb opens
by opponents, no action translation) 5-12%, not_in_stage (big blind facing a limp in the push/fold arm) up to 20%
on weak fields. Full table in the JSON.

## Reading

No arm meets the rule (pooled lower bound > 0 and no field below -0.05) against the reference; most do not
reach non-inferiority. The losses are concentrated against weak opponents, where an equilibrium of the restricted
game gives up the exploitation E1-B+HU gets (e.g. fit-or-fold players who fold to normal raises). Against E1-A the
push/fold strategy is level or slightly ahead. This is a result about the restricted preflop game under check-down
continuation and the current opponents; it says nothing about a full heads-up solver.

## Decision (user, 21 December 18:36)

Recorded as negative. No confirmation on seed 9905 (seed stays unused). E1-B+HU stays the heads-up reference.
The solver is kept as a regression test (tests/test_pushfold_regression.py) and as a tool for
restricted-game exploitability and labels. Next work: 2B stack-aware preflop.
