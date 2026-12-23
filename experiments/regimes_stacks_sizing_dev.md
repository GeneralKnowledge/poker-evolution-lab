# Dev results, 21 Dec evening (exploratory; no confirmation seed used, nothing promoted)

## Sizing: three policies (dev 65 L1 fields x30, dev 66 M5 fields x30, monitor 4630 SNG exploiters x30)

| Policy | Value vs L1 fields: payout vs reference | chips bb/SNG | M5 adversarial fields: payout | X1 size-reader cost to us (chips, mean of 9 fields) | X2 over-fold attacker cost | P1 size tell |
|---|---|---|---|---|---|---|
| reference (hand-dependent sizes) | 0 | 0 | 0 | 6.2 bb | 2.2 bb | FAIL |
| 1 single size 0.75 | -0.042 [-0.080, -0.005] | -5.8 | -0.004 [-0.027, +0.019] | 0.4 bb | 2.8 bb | pass |
| 2 mixed 0.5/1.0, fixed 50/50 | +0.001 [-0.031, +0.032] | -4.7 | -0.006 [-0.029, +0.017] | 0.7 bb | 2.9 bb | pass |
| 3 opponent-sensitive | -0.043 [-0.083, -0.003] | -5.5 | -0.003 [-0.025, +0.019] | 0.3 bb | 2.9 bb | FAIL |

Trade-off: removing the size tell removes almost all of the size reader's edge (about 6 bb per SNG) and costs
about 5 bb per SNG in chips against the Level 1 fields. Mixed sizing is the only policy that keeps payout level
with the reference (chips still lower: payout and chip EV disagree here and are reported separately). The
opponent-sensitive policy did not recover the value: its "non-observant" read rarely fires correctly, and it
still leaks size information (P1 fails). X2 (over-folding) is untouched by sizing, as expected: it is probe
P3's leak, a separate gate. Per-field exploiter CIs at 30 blocks are wide.

## Regime-aware candidate on "four competent + one lunatic" tables (dev 63 x20)
evr vs reference: pooled payout +0.085 [-0.004, +0.174], chips +2.6 bb [+0.9, +4.4] per SNG; every field mean
>= 0, one field's CI above 0 (switcher3 gradual +0.205). 20 blocks are too few for per-field non-inferiority.

## Regime detection (dev 62 standard 75 bb, dev 67 deep 200 bb, x10)
Short-stack shoves are not read as tilt (alarm 0.079 / 0.054 vs 0.082 / 0.087 on competent players). Tilt
spiral caught 6/9 (standard) and 29/37 (deep), median 13-14 hands; desperate 15/30 and 42/54 (but alarm 0.18-0.22
while it is still normal); premium jammer 1/22 and 3/39 (premium hands too rare); overbettor and switcher not
caught (the read only uses pre-flop sizes so far). Deep structures roughly double the evidence per opponent.

## Stack-strategy suite (dev 64, 426 variants, 300 rollouts per root action, end-of-hand ICM)
Mean ICM regret per variant: reference 0.021 buy-ins (107 clear mistakes), ICM0 0.013 (62). Reference's most
frequent clear mistakes: folds 77 to a 6 bb shove (13/24 variants; ICM0 0 mistakes), opens 2.2 bb as the 100 bb
stack against short stacks where jamming is worth more (19), folds A7o / 55 at 5-10 bb where a jam is best (13),
calls 2.2 bb with 22/33 deep in the big blind where folding scored better (11: this includes OUR post-flop
continuation, so it says our small-pair post-flop play loses, not that set mining is wrong). Caveats:
end-of-hand ICM only, opponents are our scripted styles, regret CI approximate. ICM0 lost to the reference in
full SNGs earlier (PR 21), so per-situation regret and tournament payout disagree; both are kept.
