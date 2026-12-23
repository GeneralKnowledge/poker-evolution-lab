# C3 shove response: frozen confirmation result

Pre-registration: `experiments/c3_shove_response_prereg.md`, frozen at 49ba424 before any confirmation seed.
Runs from a detached worktree at 49ba424, seeds 9908 (SNG, 600 blocks × 9 Level 1 fields) and 9909 (grid).
Verdict applied by `research/c3_confirm.py` exactly as frozen. Nothing was tuned.

**Verdict: CONFIRMED as a candidate.** `e1b_hu_sc` is NOT promoted to the reference by this result; that is the
user's decision. What is confirmed is narrow: better tournament-equity decisions when facing a lone pre-flop
shove, with no measurable payout cost. A payout improvement is NOT shown.

## Input check (before the verdict was read)
`research/c3_verify_inputs.py` (728bada, written after the freeze, does not change the experiment):
PASS. Gate metadata matches (candidate, comparator, seed 9908, 600 blocks, standard, l1); exactly nine fields;
all 18 history files hold exactly 600 blocks; P1-P4 and the reference comparison present; grid seed 9909,
400 rollouts, 20 choices, 720 rows, every pre-registered situation exactly once, both agents in every row,
finite regrets. Output `results/c3_inputs_check.json`.

## Gates
| Gate | Result | Pass |
|---|---|---|
| G1 payout, pooled (lower bound > -0.02) | -0.0001 [-0.0031, +0.0029] buy-ins | yes |
| G1 payout, every field (lower bound > -0.05) | worst lower bound -0.014 (competent) | yes |
| G2 ICM regret, candidate - reference (upper bound < 0) | -0.0065 [-0.0081, -0.0048]; 0.0193 -> 0.0129; clear mistakes 165 -> 76 | yes |
| G4 probes no worse than reference (bound 0.02) | every P1 bin and P3 bucket within [-0.002, +0.002] | yes |
| G3 chips (reported) | grid chip regret -0.37 [-0.43, -0.31] bb; SNG chips +0.07 [-0.03, +0.17] bb/SNG | n/a |

SNG chips by field (bb/SNG): soft +0.08, competent +0.18, deceptive +0.07, weak_station +0.07 [+0.01, +0.14],
weak_passive +0.01, weak_lag -0.03, weak_fitfold -0.06, weak_beginner +0.07, weak_mixed +0.10. All but
weak_station include zero.

Replication of dev: ICM regret 0.0199 -> 0.0128 (dev seed 70) vs 0.0193 -> 0.0129 here; mistakes 164 -> 71 vs
165 -> 76.

## Not covered by the gates (reported for completeness)
- The gate's own slice check flags one powered slice, weak_lag / HJ: -3.8 [-11.1, +3.4] bb/100. Not a
  pre-registered C3 gate; with ~100 slices one flag is expected by chance. Not acted on.
- P1 and P3 still fail in absolute terms, inherited unchanged from the reference (the candidate equals it).
- Known limitation kept: from the small blind the big blind still to act is ignored.
- Grid run with PYTHONHASHSEED=0 fixed at launch (code and seed unchanged) because stack_suite seeds situations
  with Python's salted hash(); the dev grid (seed 70) cannot be regenerated exactly. Fixed after this run.
