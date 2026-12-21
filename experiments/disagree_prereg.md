# Decision disagreement analysis: E1-A vs reference bots (pre-registration)

Frozen 2026-12-20 before any confirmation-seed data was generated. Exploratory design runs:
monitor seeds 4500 (rule v1, rejected: its "equity" label used the opponents' actual cards and so
leaked outcomes) and 4502 (rule v2 below, sanity check of category sizes only).

## Question
Where do E1-A (frozen, `mathematical`) and two independent references disagree, why, and which
decision is better in chip EV? References: local SHARINGAN blueprint B-local-2e10 (`sharingan:8090`,
SHARINGAN-2 is not runnable here) and Fullhouse Bot v17 (`fullhouse`, external MIT checkout e504793).
Neither reference influences play; E1-A is not changed or trained.

## Data
`research/disagree.py --seeds 468 469 --decks 150 --K 32 --chunk 5`, tables soft / styles /
adversarial / 5xE1-A / mixed (as F0), E1-A in slot 0, all six seat rotations per deck, 100 bb cash
hands. A disagreement = different action kind, or both raise to sizes differing by >= 25% of the pot.

## Scoring (per spot and reference)
Forced-action replay from the start of the hand with copies of all agents (prefix verified identical),
hidden hole cards as dealt, future board re-shuffled for runouts 1..31 (runout 0 = real deck), common
runouts for every candidate, all-in-adjusted chips.
- **D (primary)** = EV(reference action, then E1-A continues) - EV(E1-A action, then E1-A continues), bb.
- D_own (secondary) = reference action continued by the reference itself.

## Cause categories (outcome-free, first match wins)
1. preflop (street 0)
2. sizing (both raise, different size)
3. opponent_model: E1-A re-run with opponent model reset to priors changes its decision
4. equity_noise: E1-A re-run with a different Monte Carlo seed changes its decision
5. range_narrowing: E1-A re-run with post-flop range narrowing off (narrow=0) changes its decision
6. multi_street: flop or turn with SPR >= 1.5
7. single_street: river, or SPR < 1.5

## Decision rule
`research/disagree_report.py`: per reference x category (14 tests, categories with n >= 20), mean D
with deal-clustered SE (cluster = table, seed, deck), two-sided z, Holm at 0.05.
Label "reference better" / "E1-A better" if Holm-significant, else "no established difference".
Per-table means reported; "style-dependent" flag when one table's 95% CI is above 0 and another's
below 0 (exploitation explanation). Per-spot verdict (|D| > 2 runout-SE) reported as descriptive only.
No retuning after seeing seeds 468/469.

## Not measured
Tournament (SNG) value: chip EV only; the SNG simulator is not in this repo yet.
Opponent ranges: opponents' actual cards are held fixed (the "same hidden cards" design); averaging
over spots integrates over their hands.

## Outputs
Labelled dataset `results/disagree_468_469.jsonl.gz` (every disagreement: public state, both actions,
E1-A's re-run actions, EVs, category); report `results/disagree_report.{json,md}`; blind sample for a
third evaluator (actions shown as A/B in random order, public information only, key kept separately).
