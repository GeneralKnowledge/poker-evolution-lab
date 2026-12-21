# E1-B attack test: result (seeds 498/499)

Prereg `experiments/e1b_attack_prereg.md` (653722e). E1-B = `e1b:conf,0.4` unchanged, E1-A frozen.
Each arm vs five copies of one frozen profile, 2 seeds x 400 decks x 6 seats, 300-hand sessions.

## Verdict under the frozen rule: NOT DEMONSTRATED (neither "survives" nor "exploited")
No profile shows a Holm-significant loss, but the bluffer's lower bound (-30.5) misses the -25 bar.

| Profile | E1-B - E1-A (bb/100) | Holm | E1-B fold rate vs bluffs / vs value bets (E1-A) |
|---|---|---|---|
| value bettor | **+33.8 [+12.9, +54.7]** | gain | - / 0.66 (0.43) |
| frequent bluffer | -2.0 [-30.5, +26.5] | - | **0.72 (0.46)** / 0.61 (0.41) |
| aggressive balanced | +19.2 [-3.7, +42.1] | - | 0.68 (0.52) / 0.50 (0.38) |
| calling station | +0.2 [-0.2, +0.5] | - | - / 0.42 (0.42) |
| adaptive switcher | +21.0 [-2.4, +44.5] | - | 0.75 (0.46) / 0.65 (0.42) |

Value-vs-bluffer contrast: +35.8 [+0.5, +71.1] bb/100. The read is real against the value bettor and
its gain disappears against a bluffer with the same showdown rate, but the bluffer does not beat E1-B
by a detectable margin: E1-B folds far more often to bluffs (0.72 vs 0.46), and those lost pots are
roughly paid back by the value bets it also folds to.

## Wrong-fold replay (E1-B vs itself with the margin shift off; same beliefs, same RNG)
Net value of the extra folds (call - fold, E1-B continues; positive = folding was wrong), bb/100,
deal-clustered CI: value -10.1 [-19.4, -0.8] (folds right), bluffer +2.2 [-12.0, +16.5],
aggbal +1.1 [-10.2, +12.4], switcher -1.9 [-13.8, +10.0], station 0. Data
`results/e1b_attack_folds_summary.json`, spots `results/e1b_attack_folds.jsonl.gz`.

## Recognition speed and early activation (E1-B)
Mean competence weight w by hand of session (value / bluffer): 0-50: .17/.18, 50-100: .44/.42,
100-200: .65/.62, 200-300: .74/.73. The weight cannot tell the two apart at any point: it reads
showdown frequency only. Station: w ~0 from hand 50. 10-15% of the extra margin was applied before
the bettor had 10 showdown observations.

## What it means
The rule keys on a signal that does not separate value bettors from bluffers. It holds up here only
because folding more to a player whose bets are 42% bluffs is close to break-even at these sizes.
A bluffier or larger-sizing attacker could flip it. The missing piece is a per-player bluff estimate
from shown-down bets, kept as "unknown" until observed (the E2 "unknown != average" principle).
Chip EV, cash 100 bb, extreme 5-copy tables; SNG not measured.
