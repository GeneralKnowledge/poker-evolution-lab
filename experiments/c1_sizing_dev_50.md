# C1 balanced sizing: dev screen result (seed 50, 100 blocks per field) — NEGATIVE

Pre-registration: `experiments/c1_sizing_prereg.md` (draft). Grand plan: M1 probe P1, M2 exploiter X1.
Data: `results/c1_l1_bal{0.5,0.75,1.0}_50.json` (+ `_probes.json`), `results/c1_exploiters_bal*_4610.json`.

| Size | Pooled payout vs reference | Pooled chip EV (bb/SNG) | P1 upper bounds | X1 heads-up cash edge (4610 / 4611) |
|---|---|---|---|---|
| 0.5 | -0.029 [-0.057, -0.000] | -8.6 [-10.1, -7.1] | pass (max 0.078) | -101 / -71 |
| 0.75 | -0.038 [-0.061, -0.015] | -4.3 [-5.3, -3.3] | pass (max 0.088) | 0 / +12 |
| 1.0 | -0.041 [-0.058, -0.023] | -1.8 [-2.4, -1.2] | pass (max 0.097) | +76 / +72 |
| reference | 0 | 0 | fail (half-pot 0.40) | +96 / +99 |

Selection rule (fixed before the run): among arms passing P1, the highest pooled payout = size 0.5. It fails
pooled non-inferiority (lower bound -0.057 vs margin -0.02), so **C1 is not confirmed and 9906 stays unused**.

Reading: one size for value and bluffs removes the size tell (P1 passes at every size; X1 loses its edge at
0.5), but against the nine Level 1 fields it costs 0.03-0.04 buy-ins per SNG. Those fields do not exploit the
tell, while smaller value bets earn less from them (0.5) and pot-size bluffs cost more (1.0). Per-field
non-inferiority cannot be judged at 100 blocks (half-width ~0.07 > 0.05 margin).

Implication for M1/M2: passing P1 by changing sizing alone costs strength. The next sizing attempt should come
with the ranges work (M3/M4): size chosen per spot with bluff frequencies set so each size's range is mixed,
rather than one size for everything. Recorded as a negative result, not as progress.
