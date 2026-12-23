# Candidate F1 (first-in shove-or-fold when short): dev result — NOT CARRIED FORWARD

Candidate `poker/agents/l1_firstin.py` (`e1b_hu_f1:<max_bb>:<scale>`): first in, not small blind, effective
stack <= max_bb -> all in with the push/fold width (icm0.shove_width x scale), else fold; everything else L1.1.

## Hand-level (audit grid, dev 96, stored root values): ICM regret 0.048 (L1.1) -> 0.030-0.037 for every arm
## Tournament payout (Level 1 gate, candidate mode vs L1.1, dev seed 97, 100 blocks x 9 fields)
| max_bb (scale 1.0) | pooled payout, buy-ins [95% CI] | chips bb/SNG | worst fields |
|---|---|---|---|
| 8 | -0.018 [-0.029, -0.007] | -0.08 | weak_fitfold -0.059, deceptive -0.058 |
| 11 | -0.037 [-0.051, -0.023] | -0.36 | deceptive -0.093, weak_fitfold -0.081 |
| 15 | -0.047 [-0.066, -0.029] | -0.51 | deceptive -0.137, weak_fitfold -0.136 |
Results: results/f1_l1_dev_97_{8,11,15}_1.0.json (+ _probes).

**Every arm loses tournament payout, more the deeper the cutoff**, although the hand-level grid said all of them
cut regret by about a third. The candidate is not pre-registered and no confirmation seed is used. No further
F1 tuning: the arms disagree with the grid in sign, so tuning against the grid would chase a wrong target.

## Why the grid and the tournaments disagree (to be checked, not yet shown)
- The grid's responders (tight, calling station, aggressive) are not the Level 1 fields. Against fit-or-fold
  and deceptive players (the worst fields here) a small open wins the blinds cheaply and keeps weak hands out
  of all-in confrontations; shoving puts the stack at risk against exactly the hands that continue.
- Grid value is end-of-hand ICM, not the rest of the tournament.
So the audit's headline ("open-instead-of-shove is 65% of first-in regret") is a statement about the grid's
responder population, not about the fields L1.1 is judged on.
