# R1: robustness training for PPO s48 (pre-registration, FROZEN)

Status: FROZEN 2026-12-20 ~00:15Z, before any R1 run. The user confirmed both thresholds on 2026-12-20 00:09Z
(decision card: "Confirm: -100 exploit, -25 win rate"). Runner: `experiments/r1_run.sh`. Any later change to
this file is an amendment, dated, and listed at the end; results never change the rule.

## Question

Can PPO s48 be made harder to exploit without losing its held-out win rate?

Primary criterion (user's wording): **reduce the trained exploiter's profit without materially reducing
PPO s48's held-out population win rate.**

## Fixed parts

| Item | Value |
|---|---|
| Starting policy | `training/checkpoints/ppo_s48.npz`, frozen. Never overwritten; every arm starts from a copy |
| Architecture | PolicyNet as in s48 (same parameter count, same 48-sample features). No bigger model in any arm |
| Rules / observations / actions | PokerKit, current observation and action set, unchanged |
| Compute | cloud CPU only (4 workers). No laptop, no GPU |
| Learner budget per arm | 2000 PPO iterations x 4 workers x 8 decks x 6 rotations = 384K learner hands, same lr / clip / entropy as s48 |
| Training seeds | train range only (>= 10000), one disjoint block per arm |
| Exploiter compute | counted and reported per arm (arms B-D spend extra hands training exploiters); the learner budget is what is matched |

## Arms

| Arm | Opponents during training | Purpose |
|---|---|---|
| R1-A | the s48 streams unchanged (self-play, history, the 12 fixtures) | control: does more of the same training alone change anything |
| R1-B | A + a fixed exploiter mixture: the three ABR round-2 exploiters (vs E1-A, vs s48, vs router) | does a fixed set of exploiters help |
| R1-C | A + a refreshed exploiter population: every 250 iterations a new exploiter is trained against the current checkpoint (bc_s48 init, fixed budget) and added; older exploiters stay in the league | **first serious experiment** |
| R1-D | PSRO-style: meta-game over the league, opponent mix from its meta-solution | later; specified after R1-C reports |

League (B, C, D): PPO s48, E1-A, the starting styles (LAG = style:aggressive, TAG = style:tight, station,
over-bluffer = style:bluffer), the trained exploiters, and earlier robust checkpoints of the arm itself.
Share of seats given to exploiters: fixed per arm before running (proposed 1 of 5 opponent seats in B and C).

Order: R1-A and R1-C first (C is the experiment, A is its control), then B, then D.

## Evaluation (independent of training)

1. **Exploitability, fresh exploiters.** For each final arm checkpoint and for s48 itself, train a NEW
   ABR exploiter with `research/exploit_abr.py` (bc_s48 init, 3000 iterations, about 576K hands, exploiter
   seeds disjoint from every exploiter used in training). No exploiter used in training is used here.
   Evaluated on unused confirmation seeds (proposed 485 and 486, 1000 decks each), together with the
   untrained control (`--iters 0`).
2. **Held-out population win rate.** Each arm vs s48 directly, paired on the same deals, on the held-out
   tables H1-H3 at fresh held-out seeds (proposed 510-512, 1500 decks per table), recorded in
   `experience/seeds.py` before running. Also each arm vs E1-A on the same deals, for continuity.
3. **Dev table and robustness board** reported for context only (soft, styles, adversarial, 5xE1-A, mixed).

## Decision rule

An arm meets the criterion only if both hold:

- **Exploitability down:** its fresh-exploiter edge is below s48's fresh-exploiter edge, difference larger
  than 1.96 x combined standard error on the pooled confirmation seeds, and lower on each seed.
  Minimum effect size (confirmed by the user): the pooled reduction is at least
  100 bb/100, about a third of s48's round-2 exploiter edge (+303 / +391). Context from round 2 (exploratory,
  equal budget): the router fallback's trained exploiter reached only +20 / -15 bb/100, so an edge far below
  s48's is reachable by some policy at this exploiter budget.
- **Win rate kept:** pooled held-out (arm - s48) lower 95% bound above -M bb/100, with no Holm-significant
  loss on any held-out table. M = 25 bb/100 (about a tenth of s48's held-out edge over E1-A; confirmed by the user).

Otherwise "not demonstrated". A failed arm is reported as failed; no retuning on the evaluation seeds;
ABR values are lower bounds, so a small value is never reported as "unexploitable".

## Seeds (reserved in experience/seeds.py with this commit)

- confirm 485, 486: R1 exploitability evaluation (1000 decks each)
- held-out 510, 511, 512: R1 held-out win rate (1500 decks per table)
- train, actor seed = base + iteration x 1000 + worker, blocks disjoint:
  R1-A 30,000,000; R1-B 40,000,000; R1-C 50,000,000; R1-C in-training exploiter k (k = 0..7) 60,000,000 + k x 1,000,000;
  evaluation exploiters 80,000,000 + i x 5,000,000 (i = 1 s48, 2 A, 3 B, 4 C)

## Implementation details fixed now

- Learner: `training/ppo.py` from `ppo_s48.npz` (exact weight round trip), 4 workers x 8 decks per iteration,
  lr 3e-4, fresh Adam, iterations 1-2000, checkpoint every 10 iterations, historical stream = last 12 of the
  arm's own checkpoints; in B and C also always ppo_s48. No in-training evaluation.
- Exploiter seat: in B and C, when the league is non-empty, one of the four fixture seats goes to an exploiter
  drawn uniformly from the league each actor job.
- R1-B league: the three round-2 ABR exploiters (training/checkpoints/r1_league_B, sha256 prefixes
  2f5a73cd vs E1-A, 4ac10e75 vs s48, 6c4eef38 vs router).
- R1-C refresh: before iterations 1, 251, ..., 1751 a new exploiter (bc_s48 init, 500 iterations, about 96K
  hands, table = exploiter + 5 copies of the current checkpoint) is trained and added; none is ever removed.
- Evaluation exploiters: `research/exploit_abr.py` 3000 iterations against the final checkpoint (it02000),
  edge = [exploiter + 5 targets] - [target + 5 targets] paired; pooled over 485/486 with combined se.
- Held-out: `research/r1_heldout.py`, arm vs s48 and (continuity) arm vs E1-A, H1-H3, seeds 510-512.
- Interrupted steps resume from their last checkpoint (container restarts); a resumed step differs from an
  uninterrupted one only by CPU float noise (~1e-7 on weights in the ABR test).

## Estimated cost (cloud CPU, 4 workers, planning only)

About 1 s per iteration: 2000-iteration arm about 35 min; R1-C adds 8 exploiter refreshes of about 500
iterations (about 70 min). Each evaluation ABR about 1 h, five targets (s48, A, B, C, later D). Held-out
evaluation about 20 min per arm. A + C + their evaluation: about 5 h.

## Amendments

1. 2026-12-20 ~00:25Z, during R1-A training, before any evaluation (user review 00:17Z: router = robustness
   benchmark, s48 = raw-strength benchmark, kept on separate boards; check R1 has not simply become passive or
   given up too much strength). Added secondary measures only; the decision rule above is unchanged.
   - Router on the robustness board at the same exploiter budget: a fresh evaluation exploiter against the
     router fallback, same protocol and seeds 485/486 (exploiter seed base 105,000,000).
   - Each arm vs the router, paired on the held-out tables at 510-512 (alongside vs s48 and vs E1-A).
   - Passivity check: VPIP, PFR, fold frequency, fold-to-bet, showdown rate, all-ins and action mix of each arm
     and of s48 on the same held-out deals. Flagged as "more passive" if pooled VPIP or PFR is more than 25%
     (relative) below s48's, or fold-to-bet more than 25% above. A flag is reported next to the result; it does
     not change the decision rule.
