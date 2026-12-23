# P1 result: opponent-conditioned post-flop shove range, `e1b_hu_ar:0.4` vs L1.1 — NOT CONFIRMED

Pre-registration: experiments/p1_allin_range_prereg.md (frozen c92c73e). Verdict applied by research/p1_confirm.py
from a frozen worktree at c92c73e; results/p1/confirm_*.json. Seeds 9916-9919 now USED.

| gate | measure | result | pass |
|---|---|---|---|
| G1 non-inferiority | pooled payout LB > -0.02, every field LB > -0.05 | pooled +0.019 [+0.014, +0.025]; worst field LB -0.013 (weak_mixed) | yes |
| G1b improvement | pooled payout LB > 0 | +0.019 [+0.014, +0.025] buy-ins/SNG | yes |
| G2 range (9919) | abs bias <= 0.03, MSE change UB < 0 | bias +0.112 -> -0.007 [-0.018, +0.003]; MSE 0.101 -> 0.080, change [-0.025, -0.017] | yes |
| G3 exploiters (9918, paired by block) | extra cost over L1.1 UB <= 0.02 each | x1 +0.006 [-0.003, +0.015]; **x2 +0.014 [+0.005, +0.023]**; x3 +0.003 [-0.006, +0.013] | **no (x2)** |

**Verdict: NOT CONFIRMED** (fails G3 on the over-fold attacker by 0.003 at the upper bound). L1.1 stays the reference.

Reported (no pass mark): chips +0.43 bb/SNG [+0.20, +0.66]. Per field payout (9916, 600 blocks): soft +0.002,
competent +0.074 [+0.050, +0.099], deceptive +0.015, station +0.006, lag +0.016, fit-or-fold -0.003, beginner +0.021,
mixed -0.002. Unfamiliar fields (9917, never used in development): heldout_a +0.013 [-0.009, +0.035], heldout_b
+0.022 [-0.001, +0.045]. Probes: P1 and P3 fail (as for L1.1); P3 shows the expected extra folding.

Reading. The range correction is real and generalises (G2 on a fresh seed; gains in 7 of 9 fields and both
unfamiliar fields). The payout gain (+0.019) is about the size of the extra amount a dedicated over-fold attacker
takes (+0.014 per SNG when one sits at the table: x2's take rises from 0.021 to 0.035), concentrated where the gain
is (competent: x2 0.025 -> 0.080). A narrower shove range is exactly what an over-fold attacker profits from; the
price guard removed the cheap-call over-fold but not this. Under the frozen rule this is a failure, not a near pass.

Next (not started; any follow-up is a NEW candidate with dev screens and fresh seeds): the safe-exploitation track
(priority 5) is the natural home: apply the correction only when the shover is not showing over-fold-attacker
behaviour, or cap how far the range moves, with the exploiter gain bound as a design target.
