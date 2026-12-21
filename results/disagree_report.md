# Decision disagreement analysis: E1-A vs SHARINGAN (local B-local-2e10) and Fullhouse v17

Prereg: `experiments/disagree_prereg.md` (frozen b2cd733 before seeds 468/469 were generated).
Data: confirm seeds 468/469, 150 decks each, 5 tables, 14,769 E1-A decisions, 6,519 disagreement spots
(`results/disagree_468_469.jsonl.gz`, the labelled dataset). Chip EV only; SNG value not measured.

## Headline
The references disagree with about a third of E1-A's decisions (SHARINGAN 32.2%, Fullhouse 33.7%).
On those spots, **swapping in the reference's action loses**: SHARINGAN -3.65 bb per spot [-4.63, -2.68],
Fullhouse -2.92 [-3.82, -2.02] (E1-A continues the hand). Letting the reference also play the rest
of the hand loses more (-8.6 / -8.4). No category shows the reference better.

| Category (frozen rule) | SHARINGAN D (bb) | label | Fullhouse D (bb) | label |
|---|---|---|---|---|
| preflop | -1.62 [-2.21,-1.03] n=2389 | E1-A better | -0.00 [-0.64,+0.63] n=2445 | no difference |
| sizing | -5.32 [-7.07,-3.58] n=315 | E1-A better | -7.00 [-8.43,-5.58] n=640 | E1-A better |
| opponent_model | -8.21 [-11.80,-4.61] n=465 | E1-A better | -7.19 [-10.80,-3.58] n=425 | E1-A better |
| equity_noise | +0.65 [-3.69,+4.98] n=131 | no difference | +0.09 [-4.97,+5.16] n=138 | no difference |
| range_narrowing | -2.18 [-20.9,+16.5] n=40 | no difference | -0.67 [-11.0,+9.7] n=29 | no difference |
| multi_street | -4.13 [-6.35,-1.90] n=988 | E1-A better | -1.25 [-3.02,+0.52] n=843 | no difference |
| single_street | -9.13 [-14.2,-4.07] n=433 | E1-A better | -12.88 [-17.8,-7.91] n=462 | E1-A better |

Holm over 14 tests. "opponent_model" = E1-A's decision changes when its opponent model is reset,
i.e. E1-A's exploitation wins those spots by 7-8 bb each.

## Style dependence (frozen flag)
By table, the reference's action is slightly better at the competent tables (styles +1.47 [+0.50,+2.44],
5xE1-A +1.18 [+0.10,+2.26] for SHARINGAN) and clearly worse at soft / adversarial / mixed (-6.8 to -7.4).
Flags raised: SHARINGAN multi_street + single_street, Fullhouse opponent_model + multi_street.
So the overall E1-A win is mostly exploitation of weak tables, as the user suspected.

## Exploratory sub-split (not pre-registered; for E1-B design only)
Mean D per spot by move pattern (E1-A -> reference):
- Competent tables, post-flop **E1-A calls, reference folds: +21.9 (SHARINGAN, n=169), +18.2 (Fullhouse, n=154)**.
  Both references agree: E1-A's post-flop calls vs competent players are its clearest leak, matching
  PR 8/9 (over-optimistic post-flop equity vs competent tables).
- Weak/adversarial tables: E1-A's value raises where the reference only calls are worth +24..+26 per spot
  for E1-A; references would open more preflop where E1-A folds (+11..+22 per spot), so E1-A is
  too tight preflop at soft tables.

## Blind third evaluator
60-spot blind sample (A/B shuffled, public info only) in `results/disagree_blind_spots.json`, key in
`results/disagree_blind_key.json`. NOT YET EVALUATED: the LLM evaluator run was stopped by a safety
filter before answering; nothing retried.

## Caveats
- D uses E1-A's continuation (isolates the single decision); a reference action may belong to a
  different plan, which D_own covers and which is worse for the references.
- Opponents' cards are held as dealt; 32 runouts of the future board; cash 100 bb, not SNG.
- SHARINGAN-2 not runnable here; the local 20B-iteration blueprint stands in.
