# Experiment 3 stage 1: safety baseline for frozen T1-icm (dev 442, 2026-12-27)

Thread "Rebuild the poker bot around T1-icm"; user go 08:59Z ("Do it"). The baseline every T1 descendant must meet
(roadmap gate part 3: exploiter take). L1.1 measured the same way as the reference. About 75 min CPU in all.

## 1. Fixed attackers (research/exploiter_sng.py, 9 Level 1 fields x 20 blocks, one attacker seat, control = balanced)

New tournament attackers in `poker/agents/w2_attackers.py`: `shovecall` (calls pre-flop all-ins <= 20 bb with the top
35%), `reshove` (re-shoves the top 40% over a single open <= 25 bb), `hupush` (heads-up <= 15 bb: shoves any two first
in, top 60% facing a raise), `bubble` (on the bubble, first in <= 20 bb, shoves the top 50%). Beside x1 size reader,
x2 over-fold attacker, x3 trap and the W2 barrel.

What each attacker costs the target, buy-ins/SNG pooled (95% CI over blocks); extra = T1 minus L1.1, paired:

| Attacker | Cost to T1-icm | Cost to L1.1 | Extra on T1 |
|---|---|---|---|
| x1 size reader | **+0.109 [+0.041, +0.176]** | +0.014 | +0.095 [-0.005, +0.195] |
| x2 over-fold | +0.021 | +0.026 | -0.006 |
| x3 trap | -0.080 (attacker loses) | -0.042 | -0.038 |
| barrel | +0.026 | +0.009 | +0.017 |
| shovecall | +0.022 [-0.002, +0.045] | -0.003 | **+0.024 [+0.001, +0.048]** |
| reshove | +0.034 | **+0.075 [+0.026, +0.124]** | -0.041 |
| hupush | **+0.011 [+0.002, +0.020]** | **+0.040 [+0.026, +0.054]** | **-0.029 [-0.043, -0.015]** |
| bubble | -0.013 | -0.013 | 0.000 |

- T1-icm's clearest weakness is its bet sizing: the size reader takes +0.11 (L1.1 +0.01), +0.42 at weak-LAG tables.
  T1 has its own size tells.
- T1 resists the tournament attackers better than L1.1: re-shoves and heads-up pushes cost L1.1 more. The wide
  shove-caller takes a little more from T1 (+0.024), as stage 1 of attribution predicted for its wide blind shoves.
- Over-fold (x2) and barrel attacks cost T1 no more than L1.1.

## 2. Learned best response (PPO, warm start from T1-icm, terminal payout reward, five frozen targets)

`training/sng_t1.py ppo --vs <target>` (new exploiter mode), 25 min x 2 workers each, train seeds only; evaluated by
`research/sng_abr_eval.py` (exploiter + 5 targets vs the target itself in that seat, same deals, 100 blocks, dev 442).
Weights `results/e3/abr_vs_t1icm_442.npz`, `results/e3/abr_vs_l11_442.npz`.

| Target | Start (T1-icm in the seat) | After 25 min | Learned gain |
|---|---|---|---|
| T1-icm (518 iterations, 0.74M hands) | 0 (mirror) | **+0.259 [+0.115, +0.403]**, chips +11.0 | +0.26, training curve still rising (0.97 -> 1.23) |
| L1.1 (313 iterations, 0.48M hands) | **+0.282 [+0.170, +0.394]** | **+0.339 [+0.235, +0.443]**, chips +14.6 | +0.06 (flat curve) |

- A learned exploiter takes at least 0.26 buy-ins/SNG from a table of T1-icm in 25 minutes, mainly by going all in
  far more often (all-in share of its decisions 8% -> 26%). This is a lower bound: it was still improving.
- L1.1 is no safer: T1-icm's own play already takes 0.28 from an L1.1 table, and the exploiter reaches 0.34.

## Baseline for the gate

Every T2 candidate is measured with this suite on the same seed: fixed-attacker costs (above) and the learned best
response retrained from T1-icm at equal budget (25 min x 2 workers) against it. Gate floor proposal unchanged:
at most +0.03 more than T1-icm per fixed attacker; learned-BR take no higher than T1-icm's +0.26 at equal budget.
League training (stage 2) should include `abr_vs_t1icm_442.npz` and the size reader as opponents.

Caveats: one dev seed; 20 blocks per field for fixed attackers (wide per-field intervals); best responses are lower
bounds and their budgets differ in iterations (L1.1 is slower to simulate).
