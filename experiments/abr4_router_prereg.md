# ABR4: router exploitability with the 150-hand-session attacker (pre-registration, FROZEN before any run)

Why: experiment D's exploiter (init ppo_s48, 25 decks x 6 hands per actor session, 960 iterations, 576K hands) was
checked on monitor seed 4303 (exploratory, 300 decks): +95 [+19, +171] against a field of 5 plain routers, while
ABR3's attacker (same init, 8-deck sessions, 3000 iterations) found -3 [-34, +27] on 455/456. ABR4 re-measures the
router with a fresh attacker of D's configuration.

Run: `research/exploit_abr.py fallback:8090,router,results/fallback_router.json --init training/checkpoints/ppo_s48.npz
--iters 960 --decks 25 --seed-base 185000000 --confirm --eval-seeds 466 467 --eval-decks 1000`

Frozen reading
- R-exploitable: pooled (inverse-variance, 466/467) exploiter edge lower 95% bound > 0 -> CONFIRMED that the router is
  exploitable by this attacker (lower bound), else NOT DEMONSTRATED.
- Reported alongside: ABR3 (-3) and D (+74). If R-exploitable is CONFIRMED, ABR3's "router robustness" is limited to
  the short-session attacker and the plan's robust base must be re-examined; no retuning of the router either way.
