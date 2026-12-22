# Range v3 (self-checking uncertainty): held-out evaluation (pre-registration)

Status: written 22 Dec, FROZEN at the commit that adds this file. Not run; the user's go is needed first.
Milestone 2 (weighted-range v2 exit condition: beats uniform on held-out evaluation). User go for this candidate:
22 Dec 12:10, after v2 failed held-out (experiments/range_v2_result.md). L1.1 unchanged (observer only).

## Candidate
`poker/reads/selfcheck.py` at this commit, on the v2 tables (`results/range_v2_tables.json`, SHA-256
744880c9fb2b4b37e1274e4deff15e91a8ed9d81030d40f3b6717f9eaa7cdfd6). For each opponent, a Bayesian mixture over
likelihood tempers tau = 1, 0.5, 0.25, 0 (prior 0.4 / 0.3 / 0.2 / 0.1), each weighted by how well it predicted
that player's own public actions, with forgetting 0.995 per action; EPS 0.01. Pinned to tau = 1 it reproduces
v2 arm A exactly (checked).

## How it was chosen (training population only, dev seeds)
- Tuning seed 83: forgetting 0.95 / 0.98 / 0.995 × priors flat / moderate (first pass), then a sharper prior
  (second pass). The selection rule was set after the first pass and before the second pass and the report
  seed: lowest pooled loss among settings that read no training opponent type worse than uniform. Chosen:
  forgetting 0.995, moderate prior (the sharper prior read `station` +0.05 worse than uniform).
- Report seed 84 (`results/range_v3_dev_84.json`), minus uniform: current −0.50, v2 K −0.66, v3 −0.56
  [−0.62, −0.50]; v3 minus current −0.06 [−0.14, +0.01]; worst training opponent: current +0.46, K +0.37,
  v3 −0.06 (all `aggressive`); coverage of the 80/95% sets: current 0.69/0.89, K 0.83/0.96, v3 0.91/0.99.
  So on the training population v3 trades some sharpness for robustness and is on the cautious side.

## Honest caveat about the held-out sets
The held-out opponent types (human, adv:sizer, adv:randomiser, adv:adapter, adv:mistake) were played once, in
the v2 held-out run (seeds 9910/9911), and this candidate was designed in response to that failure. They were not
used for fitting or tuning. Fresh seeds are used here; the result is still weaker evidence than a first look.

## Held-out runs
`research/range_v3_eval.py --heldout --forget 0.995 --prior sharp --blocks 10`, slot 0 = L1.1:
1. m5 held-out fields (adv_deceivers, adv_mixed), confirmation seed 9912.
2. m7 human-like fields (humanlike, humanlike_mixed), confirmation seed 9913.
Gates use held-out opponent types only; the arm scored is `V`. Controls U and C; v2 K reported beside it.

## Gates (unchanged from v2; 95% intervals over tournament blocks)
- G1 beats uniform: V − U upper bound < 0, on m5 and on m7 separately.
- G2 beats the current model: V − C upper bound < 0, on m5 and on m7 separately.
- G3 calibrated: pooled, the 80% set holds the true hand 75-85% of the time and the 95% set 90-100%.
- G4 no held-out type harmed: no held-out opponent type with mean V − U above +0.10 nats.
Verdict: ACCEPTED as the milestone-2 range model iff G1-G4 all pass; applied by `research/range_v3_decide.py`
(written before the runs). No tuning after the output is read.
