# Poker Understanding Benchmark (HIIT) — confirmation on seed 9943

Pre-registration: `experiments/pub_hiit_prereg.md` (commit 3ad16af, rules U1–U6, unchanged). Frozen L1.1 (`e1b_hu_sc`).
Measurement milestone, not a strategy candidate: nothing here changes L1.1.

Run: `selfplay run --seed 9943 --blocks 40 --allow-confirm` for five gated populations (mixed_competent,
competent_lunatic, overlapping, personalities, changing), plus mirror (reported, not gated) and exploiters
(adversarial, reported separately). Then `selfplay hiit` (rate 0.3, 6 paired repeats per condition).
Replays 240/240 identical in every population, 0 unmapped decisions. 11,513 call/fold decisions in the gated pool.

Units: bb per call/fold decision, chip value against the opponents' actual holdings (4,000 runouts), 95% cluster
bootstrap CI over tournaments. Conditions: A = normal L1.1; B = oracle cards; C_hand = blind to this hand's actions
(player tendencies kept); C_all = state only (no behaviour at all).

## Verdicts

| Rule | Result | Verdict |
|---|---|---|
| U1 behaviour value A − C_all > 0 pooled and in each gated population | pooled **+0.357 [+0.309, +0.407]**; every population's lower bound > 0 (weakest competent_lunatic +0.198 [+0.019, +0.346]) | **PASS: L1.1 extracts measurable decision value from legitimate opponent behaviour** |
| U2 this-hand value A − C_hand > 0 pooled | **+0.075 [+0.035, +0.112]** | **It uses this hand's actions** (small; n.s. in competent_lunatic −0.03 and changing +0.09) |
| U3 oracle gap B − A | **+0.438 [+0.385, +0.496]** | about 45% of the available information value is recovered (0.357 of 0.795) |
| U4 counterfactuals | size: 0% of 2,894 change equity; check-raise vs check-call −0.009 to −0.031, action changes 2–6%; aggressive history +0.087 to +0.101, right direction 83–89%, action changes 11–18% | reported |
| U5 fold prediction | Brier skill over a constant base rate is negative in every population (CI excludes 0 in 4 of 5; overlapping [−0.005, +0.001]) | **fold_est has no predictive skill** |
| U6 exploitability | own sizing reveals 0.241 of 1.651 bits (14.6%); small bets 53% air/draw, big 6%; exploiters x2 −7.0 [−11.1, −2.9], x3 −7.8 bb/SNG (they lose), x1 +1.1 n.s.; L1.1 payout 1.15 [1.00, 1.30] | reported; ABR is cash-only, not run |

Split of behaviour value: player tendencies (C_hand − C_all) **+0.283 [+0.252, +0.312]**, this hand +0.075.
Dev seed 304 said +0.32 / +0.26 / +0.07, gap +0.36: the confirmation replicates the direction and size.

## Where the value is lost (U3)

| Stratum | Oracle gap, bb/decision (range over the 5 populations) |
|---|---|
| Pre-flop (≈80% of decisions) | +0.03 to +0.09 |
| Flop | +0.63 to +1.03 |
| Turn | +2.8 to +3.5 |
| River | +2.9 to +12.1 |
| Facing all-in | +2.2 to +4.3 (A calls where the oracle folds in 18–27%) |
| Not all-in | +0.19 to +0.22 |
| Heads-up pot (1 opponent) | +0.86 to +1.64 |
| 2 opponents | +0.10 to +0.24 |
| 3+ opponents | ≈ 0 |
| Price ≥ 0.40 | ≈ 0 (−0.08 to +0.11) |
| Price < 0.30 | +0.35 to +3.25 |

Value is lost post-flop, heads-up, at cheap prices, and mostly by **calling when the oracle folds**
(A calls / B folds 15–35% post-flop vs B-only calls 0–10%). Equity bias facing a bet is small on average for A
(−0.02 to +0.01; MAE 0.12–0.13) against state-only +0.08 to +0.13, so the loss is in specific spots, not a global offset.

## Range calibration

L1.1's ranges score worse log loss than "any two cards" in every population (A 8.45–8.76 nats vs 7.05;
80% coverage 0.53–0.58), and C_hand is worse still (8.89–9.07). The ranges are too narrow and exclude real holdings,
yet their equity error is lower than state-only. Better-calibrated ranges exist (O1 observer, 80% coverage 0.92), but
O2 showed that using them in decisions does not pass the no-harm rule.

## Interpretation

- L1.1 is not reading-blind: behaviour is worth about +0.36 bb per call/fold decision, robust across populations,
  and most of it comes from opponents' long-run tendencies rather than this hand's line.
- It ignores bet size entirely (structural: 0% of size counterfactuals move equity) and nearly ignores
  check-raise vs check-call. Those are the clearest unused signals.
- Its fold estimate is not a prediction: it does worse than guessing the population's fold rate.
- The remaining gap (+0.44) is concentrated in heads-up post-flop and all-in calls, the same place P7 and O1 found the
  all-in optimism. This is a measurement; candidate fixes (O3 size/line-aware likelihoods, a fold model) stay separate
  experiments.

Files: `results/p7/pub/9943/` (per-population JSON, exploiters report). Decision rows:
`/mnt/project-files/poker-p7/pub-9943/`.
