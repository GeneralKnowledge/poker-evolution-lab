# ABR3: router robustness against a stronger attacker (pre-registered d4bce35, confirm seeds 455/456)

Exploiter initialised from PPO s48 (instead of R1's BC imitation of E1-A), 3000 iterations / 576K hands, table =
exploiter + 5 target copies, paired adjusted bb/100 vs the target in the same seat.

| | seed 455 | seed 456 | pooled [95% CI] |
|---|---|---|---|
| exploiter vs s48 (X-s48) | +382.6 | +348.4 | **+367.4 [+306.2, +428.5]** |
| exploiter vs router (X-router) | +4.8 | -11.5 | **-3.2 [-33.6, +27.3]** |
| untrained s48 in a router field | +19.2 | +5.4 | +11.9 [-20.4, +44.2] |

Frozen reading
1. Router robustness holds (X-s48 - X-router >= 100, z > 1.96, same sign both seeds): **CONFIRMED**
   (+370.5, z 10.6; per seed +377.8 / +359.9).
2. R1's router result was attacker-limited (X-router >= R1 +35 + 100): **NOT DEMONSTRATED** (-3.2; the stronger
   start found less than the BC start did).

Notes
- s48 beats the router by +446 at mixed tables but cannot beat a table of routers (+12, n.s.), even after 576K hands
  of training against it. s48's edge comes from weaker players at mixed tables, not from beating the router.
- Lower bounds for two attacker families and one budget; not proof of unexploitability.
- Per the pre-stated consequence: router = robust base for experiment D; s48 = strength reference / exploit layer.
