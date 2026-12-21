# C2 result: two-size mixed sizing NOT CONFIRMED (seeds 9906 / 9907, frozen d561556 + amendment 1 f3b9b44)

Applied exactly as pre-registered (`research/c2_confirm.py`, output `results/c2_decision.json`). No tuning.

| Gate | Result | Pass |
|---|---|---|
| G1 pooled payout (mix - reference), 9 fields x 600 blocks | -0.041 [-0.049, -0.032] buy-ins (margin -0.02) | NO |
| G1 every field > -0.05 | fails weak_station -0.059 [-0.087, -0.031], weak_passive -0.080 [-0.110, -0.051], weak_beginner -0.060 [-0.083, -0.036]; competent / deceptive / soft lower bounds also below 0 | NO |
| G2 P1 size tell | half-pot and pot bins excess 0.018 [0.015, 0.021]; all-in 0.079 [0.076, 0.083] (limit 0.10) | yes |
| G2 X1 cost to the candidate (900 blocks) | chips -0.85 [-2.22, +0.51] bb (mean < 1, upper < 2), payout -0.053 [-0.085, -0.021] | yes |
| G3 chips (reported) | -5.07 [-5.50, -4.64] bb per SNG | - |

Verdict: NOT CONFIRMED. The dev screen's payout parity (+0.001 [-0.031, +0.032], 30 blocks) did not hold: with
20x the data the candidate is significantly worse in payout than the reference.

Chip cost by opponent type (bb per SNG, candidate - reference): weak_station -10.6, weak_beginner -8.6,
weak_passive -7.6, weak_mixed -6.6, soft -6.5, weak_lag -4.6, deceptive -2.9, weak_fitfold -1.6,
competent -1.2. The cost is concentrated against players who call too much: the reference's pot-size value bets
extract chips from them, and half of the mixed policy's value bets are half-pot.

Context on the same exploiter seed (9907): the size reader X1 costs the REFERENCE +3.3 [+1.9, +4.7] bb of chips
per SNG but -0.011 [-0.043, +0.020] buy-ins of payout, i.e. no measurable payout cost in a six-player SNG.
So in SNG payout terms, removing the tell bought no measurable protection here, while it cost 0.04 buy-ins
against the Level 1 fields. X2 (over-fold attacker) costs both about the same (reported, not gating).

Diagnosis for the next candidate (not built; separate dev screen and fresh seeds if pursued): value size and
tell protection conflict mainly against calling stations, who do not read sizes. A candidate has to keep large
value bets where nobody exploits the tell. The opponent-sensitive policy tried this and failed on dev because its
"non-observant" read rarely fired and still leaked size information; a better read of callers (the M3 work) is
the prerequisite. Seeds 9906 and 9907 are now used.
