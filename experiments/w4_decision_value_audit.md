# W4 decision-value audit, stage 1 (dev 387)

Plan: `experiments/gate/w4_shadow_stage1.json` (passed the gate). Harness: `research/w4_shadow_audit.py`.
Rows: `/mnt/project-files/poker-w4/shadow_387.jsonl.gz`; report `results/w4/shadow_387.json`.

**Design.** Frozen L1.1 plays 9 Level 1 fields × 2 blocks (108 SNGs). At each of the 848 decisions where it faces a
post-flop bet, fair2, pop2 and the bank compute their equity on that same state. A copy of L1.1 taken just before
the decision (same random state) picks its action with each equity; L1.1's rules are unchanged. Fold, call and
every distinct chosen action are valued by 8 counterfactual rollouts of the rest of the hand. Common random numbers
are used; the actual holes are kept, the unseen board is redrawn, and opponents keep their real start-of-hand
draws. Value = change in hero's end-of-hand ICM (buy-ins, payout proxy) and chips separately. Regret = cross-fitted
best evaluated action − model's action. **Validity:** all 426 fold rollouts reproduce the real hand exactly.
Runtime 25 min (competent 16 min of it); beliefs were ~95% of CPU and rollouts ~1%.

## Result (buy-ins per decision, 95% CI; chips in bb)

| Model | Regret (ICM) | Regret (chips) | Gain vs L1.1 (ICM) | Action changed | Equity MAE |
|---|---|---|---|---|---|
| L1.1 own ranges | 0.047 [0.037, 0.058] | 2.65 | | | 0.221 |
| fair2 (exact programs) | 0.025 | 1.63 | +0.022 [+0.014, +0.031] | 27% | 0.144 |
| pop2 (field mixture) | 0.028 | 1.92 | +0.019 [+0.011, +0.027] | 24% | 0.152 |
| bank (21 programs + identity) | 0.032 | 2.10 | +0.016 [+0.008, +0.024] | 26% | 0.166 |

- **All three beliefs gain in payout and in chips**, folding more (50% → 57-62%). That is ~8 decisions per SNG,
  so about +0.13 to +0.17 buy-ins/SNG on the proxy. The ordering matches the tournament ladder (+0.29/+0.23/+0.11),
  but the bank is far closer here: its tournament deficit was partly trajectory, not decisions.
- **The model differences are all in hands 1-20.** After hand 20 fair2, pop2 and bank have the same regret
  (0.020 / 0.020 / 0.019; bank−pop2 +0.001 [−0.005, +0.007]). In hands 1-20 the bank recovers only +0.0065
  [−0.007, +0.020] vs fair2 +0.021, and pop2 sits between them (+0.015). The bank's problem is a cold start, not
  bad identification once it has data. The flat 21-program prior throws away what the population mixture knows.
- **Value is only lost where the action changes** (295 decisions, 35%). In those, L1.1's regret is 0.089, fair2
  0.025, pop2 0.034 and bank 0.043. Equity error that does not flip the action is worth nothing.
- **By field:** L1.1's loss is largest vs passive (0.084), mixed (0.063) and station (0.060); all three models
  close most of it there. They do NOT help against weak_lag (L1.1 0.030, models 0.033) or deceptive (fair2 0.045 =
  L1.1). Bank is worst vs beginner and fitfold (cold start against randomised and tight programs).
- **Where:** river and large pots (≥30 bb) carry the highest regret per decision (0.077 and 0.091 for L1.1).
  Remaining regret for all models is also highest there (~0.06): the residual is mostly not inference.
  Short effective stacks (<15 bb) are where the models remove the most (0.045 → ~0.01).
- Not yet broken down: the betting opponent's true program (rows hold only the bank's MAP guess); stage 1 has
  only 11 decisions at price ≥ 0.4.

## Gate decision

Scaling condition (a model difference > 0.005 with a sign stable across fields) is **not met** for the pooled
pop2−fair2 and bank−pop2 differences (signs vary by field; CIs include 0). It is met for every model vs L1.1. No
stage 2 for this audit. The early-hand concentration points directly at the next step the user set: a
hierarchical population-then-player oracle, scored in this same harness as a fourth model on the same states.
Its target is the hands 1-20 gap (bank −0.0083 vs pop2) without losing the bank's later parity.

## Stage 1b: hierarchical population-then-player oracle (same 848 decisions)

Plan `experiments/gate/w4_hier_stage1.json`. `HierarchicalOracle` (`poker/agents/w4_bank.py`) = the bank with its
identity prior set to the field's program frequencies (95%; 5% spread over the other bank programs as an open-set
guard), top 6 programs kept. `hier_t` also halves each hand's log-likelihood to damp the noisy 12-hand identity
update. Only these two were computed; all fair2/pop2/bank beliefs and fold/call rollouts were reused from the
stage-1 rows (0 cache mismatches; 426/426 fold rollouts reproduce). Runtime 23 min (target 15: the identity
updates, ~45% of it, were underestimated).

| Regret, buy-ins/decision | All | Hands 1-20 | After hand 20 |
|---|---|---|---|
| L1.1 | 0.047 | 0.054 | 0.043 |
| fair2 | 0.025 | 0.032 | 0.020 |
| pop2 | 0.028 | 0.039 | 0.020 |
| bank (flat prior) | 0.032 | 0.047 | 0.019 |
| hier | 0.030 | 0.041 | 0.022 |
| hier_t (damped) | 0.029 | 0.042 | 0.019 |

- The population prior removes most of the bank's cold start (hands 1-20: hier − bank +0.0065 [−0.004, +0.017],
  hier_t +0.0055), but it does not get ahead of the population mixture at any point: hier − pop2 −0.0014
  [−0.007, +0.004] overall, hier_t −0.0004 [−0.006, +0.005]; chips the same.
- After hand 20 the player-specific update adds nothing measurable over the population mixture (hier_t − pop2
  +0.0014 [−0.005, +0.007]). Even exact programs are only 0.003/decision (~0.025 buy-ins/SNG) better than pop2.
- Scaling condition (better than bank early and not worse than pop2 later in >= 6 of 9 fields): **not met**
  (hier 3/9, hier_t 4/9). Per the plan, the prior design is not scaled to tournaments.

**Reading.** On these fields, knowing the population's programs carries nearly all of the recoverable decision
value at this node; naming individual players does not add to it. The remaining regret common to every model
(~0.020/decision after hand 20, highest on the river and in pots >= 30 bb) is not an inference problem. The next
inference step with room is how the population model is obtained (learned population likelihoods) rather than
better individual identification.

## Stage 1c: learned population likelihoods (same 848 decisions)

Plan `experiments/gate/w4_learned_stage1.json`. `poker/agents/w4_learned.py` replaces program replay with a count
table P(action | context, hand bucket). Context is street, facing a bet, price band, heads-up/multiway and
effective-stack band. Actions are fold, check, call, small/big bet or raise, and all in. Buckets are pre-flop
percentile and post-flop strength percentile, plus a flush-draw flag. The model keeps the oracle's exact multiway
posterior and the L1.1 rules. The table (`poker/agents/data/w4_learned_v0.json`) is fitted
(`research/w4_learned_fit.py`) on 670K opponent decisions from plain L1.1 tournaments on dev 388, 40 blocks, ~3 min;
the audit seed 387 was never used for fitting. `learn` uses the field's own table and `learn_pool` one table for
all fields together (the field is not known).

**Offline check** (held-out dev 389, 170K decisions, `results/w4/learned_offline_389.json`): the hand bucket
lowers action log loss in all 9 fields, both streets. Post-flop gains are +0.08 (soft) to +0.31 nats (competent,
fitfold) with the field table, +0.06 to +0.26 pooled. The gate's offline condition is met.

**On the 848 states** (45 s for both models, 0 cache mismatches, folds reproduce):

| Regret, buy-ins/decision | All | Hands 1-20 | After 20 | vs pop2 |
|---|---|---|---|---|
| fair2 (exact programs, replay) | 0.025 | 0.032 | 0.020 | |
| **learn (field table)** | **0.027** | 0.036 | 0.019 | +0.0018 [−0.005, +0.009] |
| pop2 (program mixture, replay) | 0.028 | 0.039 | 0.020 | |
| learn_pool (one table) | 0.031 | 0.034 | 0.028 | −0.0021 [−0.009, +0.005] |
| L1.1 | 0.047 | 0.054 | 0.043 | |

- The learned field table recovers as much as knowing the programs: +0.021 [+0.013, +0.028] vs L1.1 and chips
  +0.90 bb/decision. That ties pop2 and is within 0.0014 of the exact-program oracle. It costs ~1/30 of pop2's time
  and needs no opponent programs at decision time.
- The pooled table (field unknown) keeps most of it: +0.017 [+0.009, +0.025] vs L1.1, −0.002 vs pop2. It is best
  in hands 1-20 (0.034, nothing to identify yet) but worse later, in competent, station and passive (0.033 /
  0.045 / 0.042 vs field table −0.001 / 0.023 / 0.033). Field-specific play is what the pooled table loses.
- Scaling condition: the pooled model is within 0.005 of pop2 (met). The condition that no field is worse than
  L1.1 is **not met**: pooled vs soft is +0.009, and the field table vs weak_lag +0.006 and deceptive +0.001.
  fair2 also fails it vs weak_lag (+0.004), so this node gives nothing against LAG for any belief.

**Reading.** A cheap learned population likelihood is as good as program replay here. The remaining gaps are between
pooled and per-field knowledge, which is an adaptation question: a pooled prior updated towards the table's
fields or players. These are familiar fields (the table was trained on them). Unfamiliar fields are the test of
whether it is learning poker behaviour or memorising these programs.

## Stage 1d: the learned table on UNFAMILIAR fields (dev 390-392)

Plan `experiments/gate/w4_learned_unfamiliar.json`. Six fields in `research/w4_fields.py` share no program with the
training fields (this is asserted): M5 adversarial mixed and deceivers, two sets of human-behaviour archetypes,
5 × the pros-fitted human-like player, and ICM/scenario players. `learn_pool` is the v0 table, unchanged, fitted on
the Level 1 fields only. `learn_u` is a reference table fitted on these fields themselves (dev 390, 450K
decisions). It shows what a learned population model could reach if it knew this population; on familiar fields
such a table tied the program-replay population oracle. pop2 was not run (program replay; the learned reference
stands in at ~1/30 of the cost).

**Offline** (dev 391, 111K actions): post-flop, the pooled table still carries hand information in 5 of 6 fields
(+0.13 to +0.19 nats over context only), against +0.16 to +0.26 for the fitted table. Against the human-like
pros it is **worse than ignoring the hand** (−0.13 post-flop, −0.02 pre-flop); pre-flop it also fails vs the
adversarial deceivers.

**Shadow pass** (dev 392, 6 fields × 8 blocks, 2,509 decisions, 4 min, validity: 1,463 folds reproduce, 0 mismatches):

| | Regret (ICM) | Gain vs L1.1 | Chips vs L1.1 (bb) | Folds | Equity bias |
|---|---|---|---|---|---|
| L1.1 | 0.059 | | | 58% | +0.001 |
| learn_pool (familiar-trained) | 0.052 | +0.007 [+0.001, +0.013] | +0.10 [−0.20, +0.40] | 71% | −0.055 |
| learn_u (fitted on these fields) | 0.031 | +0.028 [+0.022, +0.034] | +1.08 [+0.80, +1.37] | 60% | +0.005 |

By field (pooled − L1.1): adv_mixed +0.024 [+0.006, +0.041], arch_a +0.010, math +0.006, arch_b +0.006,
deceivers +0.005, **human −0.016 [−0.033, +0.002]**. The fitted table is ≥ L1.1 in all six (human +0.001).

**Reading.** The familiar-trained table generalises only weakly. It keeps a quarter of what a population-fitted
table gets (0.007 of 0.028). It does so by becoming **pessimistic**: equity bias −0.055 and 71% folds. The Level 1
training fields rarely bet without a hand, so the table reads bets from more balanced or bluffier opponents as
too strong. That is the over-fold direction an attacker exploits (W2 barrel; P1's lesson). Against the
pros-fitted human-like field it loses. The value is in the population being right, not in the table's form: fitted
to the actual opponents, the same cheap form gets +0.028. **Gate:** the scaling condition fails (one field worse
than L1.1 by > 0.005; keeps < half of learn_u). No SNG validation of the pooled v0 table.

The next question is how to get a population-right table without being told the population. One way is to update
from what is observable in play (actions plus shown cards at showdown), starting from a broad prior trained on
many diverse fields, never one narrow population.
