# ABR3: does the router's low exploitability survive a stronger attacker? (pre-registration, FROZEN before any run)

Written 2026-12-20 ~18:0xZ, before training or evaluating anything below. No retuning after results.

## Why
R1 (confirm seeds 485/486, frozen rule) measured an approximate best response at equal budget (3000 iterations,
576K hands) with every exploiter initialised from `bc_s48` (an imitation of E1-A):
s48 +396 / +421 bb/100, router +35 / +35 (each n.s.). Strength (seeds 460-464/480-484): s48 beats router +446.
Open question: is the router robust, or is a BC-initialised attacker too weak to find its leaks?

## Arms (only the exploiter's starting point changes)
| arm | target | exploiter init | train seed base |
|---|---|---|---|
| X-router | `fallback:8090,router,results/fallback_router.json` | `training/checkpoints/ppo_s48.npz` | 125000000 |
| X-s48 | `neural:training/checkpoints/ppo_s48.npz` | `training/checkpoints/ppo_s48.npz` | 145000000 |

Same as R1 otherwise: `research/exploit_abr.py`, 3000 iterations, 4 workers, 8 decks/actor/iteration, table =
exploiter + 5 target copies, seats rotate, value = paired adjusted bb/100 [exploiter + 5 targets] - [target + 5 targets].
Evaluation: confirm seeds **455 and 456** (never used before), 1000 decks each.
Also reported: the UNTRAINED s48 policy in the exploiter seat (iteration 0) on the same seeds, so training gain and
the starting edge are separate. For X-s48 the untrained value is 0 by construction (not run).

## Frozen reading
Exploitability lower bound per target = trained exploiter edge, pooled over 455/456 (inverse-variance), 95% CI.
1. **Router robustness holds** if pooled X-router edge is at least 100 bb/100 below pooled X-s48 edge, with the
   difference significant (z > 1.96) and in the same direction on both seeds (the R1 threshold).
2. **Earlier router result was attacker-limited** if pooled X-router edge exceeds R1's router edge (+35) by >= 100
   with lower 95% bound > +35 + 0 (i.e. clearly above the BC-attacker result).
3. Both 1 and 2 can be true; each is reported as CONFIRMED / NOT DEMONSTRATED. Exploitability values are lower
   bounds against this attacker family and budget, never proof of unexploitability.

## What it decides (stated in advance)
- 1 holds: router = robust base for experiment D (bounded exploitation), s48 = strength reference / exploit layer.
- 1 fails: no tested agent is a robust base; D waits for a CFR-family blueprint (P3/P4) instead.
