# ABR4: router vs the 150-hand-session attacker (pre-registered 10ee29d, confirm seeds 466/467)

| attacker vs router | bb/100 [95% CI] |
|---|---|
| ABR3 (8-deck sessions, 3000 it), seeds 455/456 | -3.2 [-33.6, +27.3] |
| **ABR4 (25-deck sessions, 960 it, same 576K hands), seeds 466/467** | **+58.4 [+19.3, +97.4]** (+75.7, +40.7) |
| for reference: D bounded agent (ABR, same config) | +73.6 [+43.4, +103.8] |
| for reference: s48 (ABR3 attacker) | +367 [+306, +428] |

R-exploitable: **CONFIRMED** (lower bound > 0). The router is exploitable by this attacker; ABR3's "router robustness"
holds only for the short-session attacker. Router is still ~6x less exploitable than s48 at these budgets, and D's
extra exploitability over the router (+74 vs +58) is within noise. Lower bounds only; router not retuned.
