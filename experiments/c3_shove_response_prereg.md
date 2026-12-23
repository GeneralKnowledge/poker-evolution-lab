# C3: frozen confirmation of the stack-aware shove response (pre-registration)

Status: FROZEN before any confirmation seed is used (user card, 22 Dec 00:31: "Frozen confirmation of C3
alone"). Milestones: M1 (payout contract) and the Stack- and Tournament-Aware Strategy requirement (R-B), M4/M6.
If it passes, `e1b_hu_sc` is a confirmed candidate; it is NOT promoted to the reference by this result.

## Frozen candidate
`e1b_hu_sc` = `poker.agents.l1_shovecall.ShoveCallAgent` (scale 1.0, 1,000 equity samples) at the commit that
freezes this file. Identical to the reference `e1b_hu` except: facing a single pre-flop all-in raise with nobody
else in voluntarily (and a tournament context), the shover's range is the push/fold width for the shover's
starting stack in big blinds and position (`icm0.shove_width`), and the agent calls iff E[ICM | call] >
E[ICM | fold]. Known limitation kept as is: from the small blind it ignores the big blind still to act.
Comparator: frozen reference `e1b_hu`. Dev evidence: `experiments/c3_shove_response_dev.md` (seeds 70, 71).

## Runs (fresh seeds; nothing else is used for this decision)
1. SNG value: `research/level1_gate.py --mode candidate --cand e1b_hu_sc --seed 9908 --blocks 600 --confirm`
   (nine Level 1 fields, standard preset, paired deals / seatings / rotations, block-level CIs, probes).
2. Situation grid replication: `research/stack_suite.py --grid shove --agents e1b_hu e1b_hu_sc --seed 9909
   --rollouts 400 --choices 20 --opponents style:tight --antes 0.125 --stages six_left bubble --confirm`
   (the same 720 situations as dev seed 70, fresh random draws).

## Gates (fixed here)
G1 Payout non-inferiority: pooled (candidate - reference) lower 95% bound > -0.02 buy-ins AND every field's
   lower bound > -0.05 (Level 1 contract margins).
G2 Situational correctness: mean over the 720 situations of (candidate ICM regret - reference ICM regret) has
   upper 95% bound < 0 (the candidate makes better tournament-equity decisions in the targeted spot).
G3 Chips (reported, no pass mark): grid chip-regret difference, SNG pooled and per-field chip differences.
G4 Exploitability: the gate's probe comparison with the reference is non-inferior (no probe worse than the
   reference's), as in the Level 1 candidate check.
Verdict: CONFIRMED iff G1, G2 and G4 pass; applied by `research/c3_confirm.py` exactly as written.

Not claimed either way: a payout IMPROVEMENT (the dev screen showed +0.002; the spot is rare in these fields).

## Rules
No tuning after seeing confirmation output; a failure is diagnosed and any change is a new candidate with a new
dev screen and fresh seeds. Runtime: about 2.5 hours of cloud CPU, run from a frozen worktree.
