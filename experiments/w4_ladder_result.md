# W4 inference ladder on seed 9970: fair vs population-known vs bank-selected (inference only, L1.1 rules frozen)

All arms decide only at "facing a post-flop bet", L1.1 rules unchanged; 50 blocks x 6 rotations x 10 fields, same
deals. Payout per SNG minus L1.1, board+deal AIVAT, Level 1 pooling (t1 apart). Fair and population use the
start-of-hand fix (fair2/pop2) in beginner, mixed and deceptive (prereg amendment 04:30). Numbers:
`results/w4/ladder_9970.json`, identification `results/w4/bank_ident_9970.json`, same-state `results/w4/bank_logs_9970.json`.
Preregs: experiments/w4_replication_prereg.md (pop 0029adf, bank d227a0e + fix 601978e).

## Headline

| Rung | Knows | Payout vs L1.1 | Share of fair |
|---|---|---|---|
| Card oracle | the bettor's cards | +0.572 [+0.533, +0.611] | |
| Fair oracle | each player's exact program and state | +0.275 [+0.245, +0.304] | 1 |
| **Population-known** | the field's program list, not who is who | **+0.227 [+0.188, +0.265]** | **0.83 [0.73, 0.91]** |
| **Bank-selected** | a 21-program bank; names each player from earlier hands | **+0.108 [+0.065, +0.151]** | **0.39 [0.25, 0.54]** |
| (T1-icm response swap, policy only) | | +0.147 | |

bank - pop = **-0.119 [-0.150, -0.087]**: identifying the program from behaviour, starting from a flat 21-program bank,
recovers LESS than simply knowing the population. Bank < pop in all 10 fields (significant in 7).

## By failure type (kept apart, as asked)

| Group | fair | pop | bank | pop share | bank share |
|---|---|---|---|---|---|
| Bias (station, passive, fit-fold) | +0.256 | +0.256 | +0.127 | 1.00 | 0.50 [0.22, 0.77] |
| Uncertainty (competent; t1 shown apart) | +0.486 | +0.416 | +0.171 | 0.86 [0.76, 0.96] | 0.35 [0.13, 0.55] |
| Hard to read (soft, competent, LAG) | +0.241 | +0.230 | +0.086 | 0.95 [0.89, 1.02] | 0.36 [0.08, 0.60] |
| t1 table | +0.074 | +0.075 | +0.004 | | |

Per field (fair / pop / bank): soft .198/.224/.123; competent .486/.416/.171; deceptive .287/.247/.246; station
.207/.207/.115; passive .306/.306/.243; LAG .140/.140/.025; fit-fold .255/.255/.023; beginner .247/-.040/-.169;
mixed .198/.077/-.021; t1 .074/.075/.004.

## Why the bank loses: the cold start, and some players it never separates

Weight the bank puts on the player's true program at the oracle's decisions, by hand number (and equity error):

| Field | hands 1-20 | 21-50 | 51+ |
|---|---|---|---|
| station | 0.65 (.145) | 0.99 (.115) | 1.00 |
| fit-fold | 0.41 (.187) | 0.80 (.137) | 0.92 (.098) |
| passive | 0.43 | 0.70 | 0.70 |
| LAG | 0.63 | 0.96 | 0.98 |
| t1 | 0.73 | 0.99 | 1.00 |
| competent | 0.35 (.160) | 0.62 (.139) | 0.66 |
| soft | 0.37 | 0.62 | 0.93 |
| deceptive | 0.34 | 0.49 | 0.49 |
| beginner | 0.15 | 0.16 | 0.10 |

Between 40% and 60% of the oracle's decisions fall in hands 1-20, while the bank is still guessing among 21 programs; that
is where its equity error and bias are worst (fit-fold bias +0.11 early vs +0.02 after hand 50). Some programs it
never separates within a tournament (passive vs station-like, deceptive switchers, the beginner's per-hand modes).
The population oracle starts every hand with the right prior; that prior is most of the value.

## Reading against the user's table

- "Population oracle recovers nearly +0.246": **largely yes**: 0.83 of the (corrected) fair oracle, 0.95 in the
  hard-to-read fields, 1.00 in the bias fields, 0.86 in competent. Individual identification can add at most
  fair - pop = +0.048 [+0.023, +0.073] pooled (+0.07 in competent).
- "Bank oracle adds substantially": **no**: it is 0.12 BELOW population. Naming a program from behaviour with a flat
  prior is expensive in the hands that matter (early, deep stacks) and never finishes for several programs.
- Implication for the learned rung: the target is a good POPULATION-level likelihood model (what players in this kind
  of field do with each hand), updated per player only on top of that prior, not per-player identification from
  scratch. A hierarchical version (population prior + per-player update) is the natural bank variant if wanted.

## Open items (not hidden)

1. Payout gaps larger than belief-quality gaps: pop vs fair on beginners (+0.29 payout with equal same-decision
   accuracy on dev 386), and bank vs pop on LAG / t1 (identified 0.96-0.99, similar equity error, yet -0.07..-0.12).
   Mean equity error may not be the payout-relevant quantity (large pots, early deep-stack spots). Worth a check
   before a learned model is scored on log loss or MAE.
2. Fair copies reproduce competent players' actions only ~80% (state changing within a hand), so "exact" is
   approximate there.
3. Closed-set bank (every true program present). An open-set bank would do worse, not better.
4. One seed (9970) for pop and bank; fair replicated on two (382, 9970).
