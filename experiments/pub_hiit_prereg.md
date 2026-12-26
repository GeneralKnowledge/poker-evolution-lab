# Poker Understanding Benchmark (PUB, incl. the Hidden Information Intelligence Test): pre-registration and dev result

Status: written 22 Dec, FROZEN at the commit that adds this file, before the confirmation run. A measurement
milestone on frozen L1.1, not a strategy candidate (user 19:22 HIIT, 19:27 PUB; first-priority experiment).
Code: `selfplay/investigate/hiit.py` (`python -m selfplay hiit RUN_DIR --out ...`).

## Conditions (identical recorded states, same decision code, only information changes)
| PUB condition | HIIT cell | What L1.1 gets |
|---|---|---|
| 1 State-only | `C_all` | own cards, board, pot, position, stacks; every opponent's range = any live hand; statistics at population priors |
| — | `C_hand` | as A, but this hand's opponent actions are ignored in ranges ("a hand this player voluntarily plays") |
| 2 Full observation | `A` | everything legally observable (what L1.1 really sees) |
| 3 Oracle | `B` | A plus the actual hole cards (they replace the modelled ranges in every equity computation) |
| — | `B0` | cards plus statistics at priors |
| 4 Counterfactual | behavioural counterfactuals | same cards, different observed behaviour: bet size, check-call vs check-raise, aggressive vs passive history |
The user's HIIT conditions B (oracle) and D (cards and behaviour) are the same cell for L1.1, whose only use of
behaviour beyond ranges is its statistics (cell B vs B0 separates those). Each condition decides 6 times with paired
random seeds; oracle equity uses the agent's own number of runouts. Values are chip EV at call/fold choices against the
actual holdings (exact when the hand is all-in; otherwise the single decision, without later betting), in bb.

## Dev result (seed 304, 20 blocks x 6 rotations per population, 30% of slot-0 decisions; exploratory)
Replays identical 720/720; no unmapped equity call. Pooled over the five evaluation populations (6,065 call/fold
decisions; mirror separately agrees):

| contrast (bb per call/fold decision) | dev 304 |
|---|---|
| behaviour value A − C_all | **+0.32 [+0.27, +0.39]**, positive in all six populations |
| of which player tendencies C_hand − C_all | +0.26 [+0.22, +0.31] |
| of which this hand's actions A − C_hand | +0.07 [+0.03, +0.10] |
| oracle gap B − A (value still missing) | +0.36 [+0.29, +0.44] |

So L1.1 recovers roughly half of what perfect card knowledge would add over state-only play (36-57% by population),
and most of that from "who this player is", little from how this hand was played. The missing value is post-flop:
oracle gap per decision about 0.05-0.10 bb pre-flop, 0.4-0.6 flop, 1.5-3.9 turn, 3.2-7.7 river, 1.0-4.6 facing an
all-in; the typical loss is A calling where the oracle folds (14-33% of all-in spots).
Range calibration: L1.1's ranges have WORSE log loss than "any hand" (8.5-9.0 vs 7.05 nats; the actual hand is
inside the 80% set only 49-57% of the time) yet better equity error (MAE 0.11-0.13 vs 0.13-0.16): hard-edged
ranges that often exclude the real hand.
Counterfactuals (~290 decisions each per population): bet size half vs double changes L1.1's equity in **0%** of
cases (it does not read size); check-raise instead of check-call lowers equity by only 0.005-0.03, changes it in
26-52% of cases and the action almost never; an aggressive instead of passive history raises equity by about 0.09
(right direction 83-88%) and changes the action in 16-19%.
Predicting the next action: L1.1's fold estimate when it bets has no skill over a constant base rate in any
population (Brier worse by 0.002-0.017) and is worse than its own fixed prior (0.45) in five of six (significantly in three).
Own sizing: post-flop size reveals 0.25 bits of 1.68 about L1.1's hand kind (15%); small bets are 54% air or draws,
big bets 7%. The scripted size reader `x2` did not take chips from L1.1 here (−2.8 bb per tournament, n.s.), so this
leak is readable but not yet exploited by our adversaries.

## Confirmation run
Seed **9943** (confirmation; reserved with the other poker threads). 40 blocks x 6 rotations = 240 SNGs per population;
populations `mixed_competent`, `competent_lunatic`, `overlapping`, `personalities`, `changing` (gated) and `mirror`
(reported); 30% of slot-0 decisions, 6 repeats; plus `exploiters` (adversarial, reported separately):

    python -m selfplay run --population POP --seed 9943 --blocks 40 --allow-confirm --out RUN
    python -m selfplay hiit RUN --out RUN/hiit.json
    hiit.pooled({...the five gated populations...})

## Rules (95% bootstrap over (population, block))
- **U1 (the user's acceptance criterion).** Behaviour value A − C_all: lower bound > 0 pooled AND in each of the
  five gated populations → "L1.1 extracts measurable decision value from legitimate opponent behaviour".
- **U2.** This-hand value A − C_hand: lower bound > 0 pooled → "it uses this hand's actions", else "no evidence it
  uses this hand's actions beyond player tendencies".
- **U3 (where value is lost, reported).** Oracle gap B − A pooled with CI, and its split by street, facing all-in,
  price and number of opponents.
- **U4 (counterfactuals, reported).** Share of size counterfactuals that change equity (structural expectation 0);
  check-raise and history directions.
- **U5 (prediction, reported).** Brier skill of L1.1's fold estimate over a constant base rate, per population.
- **U6 (exploitability, reported).** Own-sizing information and the adversarial population's take; the ABR exploiter
  (research/exploit_abr.py) is cash-game only and is not run here.
No rule changes after this file is committed.

## Limits
Chip EV, not ICM. Single-decision values for non-all-in calls ignore later streets. Self-play populations only. The
reader hook (`--reader module:function`) lets other threads score their readers on the same states; those arms are
not part of these rules.
