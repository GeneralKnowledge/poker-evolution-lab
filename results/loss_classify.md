# Loss-classification diagnostic (EXPLORATORY: dev seeds 430/431, 1000 decks x 6 seats per table and seed)

`research/loss_classify.py`. Each subject decision is checked after the hand against an evaluation-only oracle
(all hole cards known; one street at a time, no implied odds). Flags are *candidate* mistakes in hindsight, so
compare them between agents and tables. Net = result of every hand carrying the flag (won or lost), bb/100 hands.

## Net bb/100 in flagged hands
| subject | table | net overall | bluff called | call error | of which range estimate | fold error |
|---|---|---|---|---|---|---|
| E1-A | soft | +501 | +44 | -69 | -77 | -10 |
| E1-A | styles | -18 | -121 | -180 | -179 | -5 |
| E1-A | adversarial | +556 | +13 | -94 | -101 | -9 |
| E1-A | 5xE1-A | +9 | -106 | -169 | -167 | -5 |
| PPO s48 | soft | +989 | +112 | +20 | n/a | -46 |
| PPO s48 | styles | +110 | -71 | -45 | n/a | -17 |
| PPO s48 | adversarial | +1204 | +124 | -46 | n/a | -23 |
| PPO s48 | 5xE1-A | +130 | -82 | -48 | n/a | -17 |
| router | soft | +581 | +23 | -62 | n/a | -11 |
| router | styles | +41 | -99 | -122 | n/a | -7 |
| router | adversarial | +603 | -23 | -105 | n/a | -8 |
| router | 5xE1-A | +52 | -92 | -119 | n/a | -7 |

("range estimate" = call or fold errors where the agent's own equity estimate was on the wrong side of the price;
only E1-A reports an estimate. The range-estimate column overlaps the call/fold columns.)

## Findings
- Implementation: 0 corrected choices (free folds, closed raises, under-minimum raises) in 72,000 subject hands.
- E1-A: its biggest leak is calling with an over-estimated equity; nearly all its call errors come from its range
  estimate (-77 to -179 bb/100). Its called bluffs cost a further ~-110 bb/100 against competent tables.
- PPO s48: calls are cheap; bluffs pay off against weak tables (+112/+124) and lose against competent ones
  (-71 styles, -82 5xE1-A). Folding too much is its most costly per hand (-4 to -8 bb per flagged hand).
- Router: call errors are its largest leak (-62 to -122 bb/100), the same pattern as E1-A, which it falls back to.
- Opponent-model and value-folded flags are rare (< 1 per 100 hands) and small.

Limits: the oracle uses the actual cards (a fold correct against a range can be flagged), and the router and
PPO s48 report no equity estimate, so range-estimate errors cannot be separated from rule errors for them.
Held-out seeds and styles were not used.
