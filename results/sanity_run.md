# Decision sanity checker run (EXPLORATORY: dev seeds 432/433, 500 decks x 6 seats, 4 tables)

`poker/evaluation/sanity.py` checks legality (free folds, closed raises, under-minimum raises, raises above the
stack), effective stack, pot-odds consistency with the agent's OWN reported equity, range sanity, and the
information boundary. It reads only the agent's `Obs` and its own reasoning, so it can run live.

| subject | decisions | issues per 1000 decisions |
|---|---|---|
| E1-A | 41,601 | pot-odds warning 0.02 (one fold at own equity 0.35 vs price 0.30) |
| PPO s48 | 54,865 | none |
| router | 42,112 | none |

No legality, effective-stack, range or information issues for any agent.

Limits: pot-odds consistency can only be checked where an agent reports an equity estimate (E1-A). PPO s48's
equity feature is against random hands, not a range, so it is not used as its belief; the router does not
pass through E1-A's estimate. With equal 100 bb stacks the effective-stack check can hardly trigger; it matters
for uneven stacks (SNG).

Implication for the decision-supervisor experiment: a supervisor that intervenes only on a concrete rule
violation would almost never fire on these agents. Their measured leaks (loss diagnostic, PR 8) are judgement
errors (over-estimated equity, bluffs into competent opponents), not rule violations.
