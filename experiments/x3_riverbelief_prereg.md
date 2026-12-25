# X3: Level 1 no-harm screen of the river belief candidate (pre-registration)

Status: FROZEN at the commit that adds this file, before seed 9930 is used. User card 2026-12-25 02:06Z: "Level 1
no-harm screen only" (the Slumbot live run was dropped as underpowered: +/-26 bb/100 alone, about +/-37 against
L1.1's earlier run, for an expected effect of 5-10 bb/100). Parent: frozen L1.1 `e1b_hu_sc`, which stays the
reference whatever the result. This is a no-harm screen, not a strength claim and not a promotion.

## Frozen candidate

`e1b_hu_rb` = `poker.agents.l1_riverbelief.RiverBeliefAgent` with `poker/strategy/beliefs.py`, at this commit.
Identical to L1.1 except: on the river, one opponent left, nothing to call, when L1.1 chose "value bet", it builds a
1,326-weight belief (prior = L1.1's own preflop width, 5% uniform floor; updated on the opponent's calls and raises
facing bets this hand with a potential-aware strength, P(continue | h) = sigmoid(8 (strength - t)), t matched to that
opponent's continue rate for the street and bet-size bucket, counted online and shrunk to 0.50 / raise 0.08 with
weight 20; tremble 0.05) and checks instead when EV(bet) <= EV(check-down) under that belief. Nothing is fitted on
Slumbot or on any Level 1 field.

Offline evidence (Slumbot replay, PR 30): belief log loss -0.39 +/- 0.07 vs L1.1 after 2+ calls (held-out);
river equity vs continuing hands 0.478 predicted / 0.465 actual (L1.1 stated 0.758); chip effect +4.9 +/- 11.2
bb/100, not shown. Replay of all 20,000 logged hands: 518 of 1,061 spots become checks, every other decision
identical.

## Run (fresh confirmation seed; nothing else is used for the verdict)

    PYTHONPATH=. python research/level1_gate.py --mode candidate --cand e1b_hu_rb --seed 9930 --blocks 600 \
        --hist <hist dir> --confirm --out results/x3/level1_9930.json

9 Level 1 fields, L1.1 as comparator, paired deals / seatings / rotations, 600 tournament blocks per field.

## Gate (the Level 1 candidate contract, applied by level1_gate.py as written)

PASS (no harm) iff all of: pooled payout lower 95% bound > -0.02 buy-ins; pooled chip EV lower bound > -1 bb/SNG;
every field's payout lower bound > -0.05; powered slices non-inferior (10 bb/100); probes P1 and P3 non-inferior to
L1.1. Reported, no pass mark: improvement claim (pooled payout lower bound > 0), per-field payout and chips, stage
results, how often the belief check fires (from the candidate's histories).

## Not covered (stated, not claimed)

Slumbot chips; unfamiliar fields (m5_heldout); targeted exploiters (the change only removes bets, it adds no
folds, but over-betting attackers were not tested). Seeds 9931-9934 stay unused unless a new prereg names them.

## Rules

No tuning after any output from seed 9930. A failure is diagnosed, and any change is a new candidate with new dev
screens and a fresh seed. Seed 9930 is spent once the run starts. Runtime estimate 3-4 h of cloud CPU, from a clean
worktree at the freezing commit.
