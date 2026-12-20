# Experiment D: bounded exploitation on the robust router base (pre-registration, FROZEN before evaluation)

Agent `bounded:8090` (poker/agents/bounded.py): the router fallback plays by default; PPO s48's action is played only
when a logistic gate on s48's own public opponent features gives P(exploitable field) >= 0.9 after >= 50 hands.
Gate fitted on monitor seeds 4300/4301 (results/d_gate.json, research/d_bounded.py); frozen from here.
Gate check (4301, share of decisions in s48 mode): soft 0.99, adversarial 1.0, mixed 1.0, styles 0.22, 5xE1-A 0.21,
5x router 0.09, 5x SHARINGAN 0.02, 5x s48-exploiter 0.0.

## Evaluation (confirm seeds never used before)
S. Strength, seeds 457/458, 500 decks x 6 rotations per table, tables soft / styles / adversarial / 5xE1-A / mixed
   (as the challenger comparison). Paired: bounded - router (primary), bounded - s48 (reported).
X. Exploitability, `research/exploit_abr.py bounded:8090 --init training/checkpoints/ppo_s48.npz --iters 3000
   --seed-base 165000000 --confirm --eval-seeds 459 465 --eval-decks 1000` (the ABR3 attacker: same init, budget,
   table shape; ABR3 values s48 +367, router -3).

## Frozen reading
- S1 stronger than the robust base: pooled (bounded - router) lower 95% bound > 0 and no table with a Holm-significant
  loss (5 tables, alpha 0.05).
- X1 bounded: pooled exploiter edge vs bounded, upper 95% bound < +100 bb/100.
- D succeeds only if S1 and X1 are both CONFIRMED; each reported CONFIRMED / NOT DEMONSTRATED. Exploitability is a
  lower bound for this attacker family and budget. No retuning of gate, thresholds or arms after results.
