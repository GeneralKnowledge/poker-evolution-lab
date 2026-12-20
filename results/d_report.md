# Experiment D: bounded exploitation on the router base (pre-registered 4a0b346 + amendment 1)

Router plays by default; PPO s48's action is used when a gate on s48's public opponent features says the field is
one s48 beats (P >= 0.9 after 50 hands).

## Strength (confirm seeds 457/458, 500 decks x 6 rotations per table)
| bounded minus | soft | styles | adversarial | 5xE1-A | mixed | pooled |
|---|---|---|---|---|---|---|
| router | +480.9 | -31.0 | +366.5 | +13.3 | +486.5 | **+263.3 [+225.9, +300.6]** |
| s48 | -183.1 | -134.2 | -300.3 | -84.4 | -191.2 | -178.6 [-217.3, -140.0] |

S1 (beats the robust base, no Holm-significant table loss; styles -31 p 0.07): **CONFIRMED**.

## Exploitability (ABR3 attacker: init s48, 576K hands; amendment 1: 150-hand actor sessions so the gate can fire)
| target | exploiter edge, pooled bb/100 |
|---|---|
| router (ABR3) | -3 [-34, +27] |
| **bounded (seeds 459/465)** | **+73.6 [+43.4, +103.8]** (+89.5, +54.5) |
| s48 (ABR3) | +367 [+306, +428] |

X1 (upper bound < +100): **NOT DEMONSTRATED** (103.8). D as a whole: NOT DEMONSTRATED.

## Reading
- The exploit layer keeps most of s48's gain on weak fields and adds +263 over the router, at a measurable
  robustness cost: an attacker now wins about +74 (lower bound) instead of ~0, about a fifth of what it wins from s48.
- The gate is the leak: an attacker can look weak enough to switch on s48, then punish s48. Short eval sessions
  (150 hands, agent state reset per chunk) and a gate that rarely fires on styles/5xE1-A also cost strength vs s48.
- Not retuned. Candidate next steps (new pre-registration each): a stop-loss that returns to the router when s48-mode
  results go negative, or a gate on the reader's per-player beliefs instead of table averages.
