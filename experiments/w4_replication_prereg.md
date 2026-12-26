# W4 replication + population-known oracle: preregistration (FROZEN before any seed-9970 data)

User decision 25 December 23:04Z: replicate W4 on a fresh seed with the method, opponent programs, leak test and
evaluation frozen; no tuning against the new seed. Then run the population-known oracle on the same seed and
decision-state protocol. Diagnostic only: L1.1 frozen, nothing promoted, L1.1's response rules unchanged.

## Frozen

- Code: this commit. Oracle `poker/agents/w4_fair.py` exactly as in f29da9c (the dev 382 run): reps 4 (pre-flop,
  per starting-hand class), post_reps 2, eps 0.05, joint 400, node post_facing. Card-revealing oracle
  `poker/agents/w3_oracle.py`, swap `poker/agents/w3_swap.py`, as on 382.
- Opponent programs: the nine Level 1 fields (research/level1_fields.py) + five T1-icm (`t1`), as on 381/382.
- Leak test: `tests/test_w4_fair_leaks.py` must pass on this commit before the run (done: pass).
- Seed **9970** (confirmation range, claimed by this thread, registered in experience/seeds.py), 50 blocks x 6
  rotations per field and arm, standard SNG. Arms: L1.1, `fair_post_facing`, `info_post_facing`,
  `swap_post_facing`. Runner `research/w1_play.py --confirm`.
- Estimators: payout per SNG minus L1.1, paired by block, Level 1 pooling (0.5 original + 0.5 league), board+deal
  AIVAT per hand (`research/w1_attr.py score`) primary, raw beside, chips (all-in adjusted bb) beside.
  `research/w3_swap_report.py`. Same-state diagnostics from the fair arm's log, `research/w4_fair_logs.py`.

## Questions and pre-set reading (not a promotion gate)

R1 Replicates: fair - L1.1 pooled payout lower 95% bound > 0, AND point estimate >= +0.12 (half the dev value).
R2 Field consistency: point estimate > 0 in at least 8 of 10 fields (reported per field, never only pooled).
R3 Ceiling gap: card oracle - fair, paired, pooled lower bound > 0 (information still hidden).
R4 Fraction: (fair - L1.1) / (card - L1.1) reported with a bootstrap interval over blocks.
R5 Failure types (same states, fair arm's decisions), kept separate:
    bias fields (weak station, passive, fit-fold): L1.1 equity bias > +0.08 and fair |bias| < 0.04
    uncertainty fields (competent, t1): L1.1 |bias| < 0.04 and fair MAE < L1.1 MAE by >= 0.05
    hard-to-read (soft, competent, weak LAG): bits on the true hand < 1.0
Each reported as holds / does not hold on 9970; the dev values are in experiments/w4_fair_oracle_382.md.

## Population-known oracle (second run on 9970, frozen separately before it runs)

Defined after the replication starts and before its own run; its prereg section will be added to this file with
its commit hash, without looking at any 9970 result of the population arm. It may use the replication's L1.1 and
card-oracle arms as references (same seed, deals, rotations).

## Population-known oracle on 9970: FROZEN (added before any population-arm data; the replication run is in progress and none of its results have been read)

- Agent `w4pop:<field>` = `PopulationOracleAgent` in `poker/agents/w4_fair.py` (this commit): the fair oracle with
  each opponent's likelihood replaced by the per-hand mixture over the field's programs (weights = share of seats
  in the field list), each program a FRESH instance (code and configuration, none of the individual's learned
  statistics), no carry-over between hands. All fair-oracle parameters unchanged (reps 4, post_reps 2, eps 0.05,
  joint 400). Arm `pop_post_facing`, seed 9970, 50 blocks x 10 fields, `--confirm`, logs as for the fair arm.
- Populations: soft, competent, deceptive, weak_mixed = 5 programs each; weak station / passive / LAG / fit-fold /
  beginner and t1 = one program (there the arm differs from the fair oracle only by the individual's learned state).

Reported (no pass mark; the user's reading table decides the interpretation):
P1 pop - L1.1 pooled and per field (payout AIVAT primary, raw, chips).
P2 share of the fair oracle's gain recovered, (pop - L1.1)/(fair - L1.1), pooled with a bootstrap interval over
   blocks, and separately for the multi-program fields (soft, competent, deceptive, weak_mixed) and the
   single-program fields.
P3 pop - fair paired, pooled and per field.
P4 same-state diagnostics of the pop arm's decisions (equity error, bias, bits on the true hand), kept separate for
   bias fields (station, passive, fit-fold), uncertainty fields (competent, t1) and hard-to-read fields (soft,
   competent, LAG). Never only one aggregate.
Reading (user, 23:04Z): pop close to fair -> population inference suffices; pop well below fair in the
multi-program fields -> identification matters (bank-selected oracle next).

## Bank-selected oracle on 9970: FROZEN before any bank-arm data on 9970 (the population run is in progress and none of its results have been read)

- Agent `w4bank` = `BankOracleAgent` in `poker/agents/w4_bank.py` (this commit; `w4_fair.py` unchanged). Bank = the
  21 distinct programs of the ten W1 fields, fresh instances, uniform prior; the oracle is not told the field.
  After each hand, per player (public table name), log pi_k += log mean L_k(this hand's actions | h) over the shown
  hand, else 12 hands drawn from the unblocked combos. At a decision: mixture over programs with pi_k >= 0.02,
  at most 4, renormalised; everything else as the population oracle (reps 4, post_reps 2, eps 0.05, joint 400).
  Leak audit `tests/test_w4_bank_leaks.py` (never reads the table's hole cards with diagnostics off; records carry
  no cards; posterior keyed by public names) passes. Dev smoke only on seed 385 (1 block, competent and
  weak_station; used to time it, nothing tuned).
- Arm `bank_post_facing`, seed 9970, 50 blocks x 10 fields, `--confirm`, logs `banklog_<field>.jsonl`.
- Caveat stated in advance: the bank contains every true program (closed set). An open-set bank is a later rung.

Reported (no pass mark; the user's reading table decides):
B1 bank - L1.1 pooled and per field (AIVAT primary, raw, chips).
B2 share of the fair oracle's gain, pooled with bootstrap interval, multi-program and single-program fields.
B3 bank - pop paired, pooled, multi-program, single-program and per field ("bank adds substantially" = B3 lower
   bound > 0 in the multi-program fields).
B4 identification: posterior weight on the player's true program at the oracle's decisions, by field and by hand
   number band (1-20, 21-50, 51+); same-state equity error, bias and bits kept separate for bias fields
   (station, passive, fit-fold), uncertainty fields (competent, t1) and hard-to-read fields (soft, competent, LAG).

## Amendment 2026-12-26 04:30 UTC (after reading the population result; bank run stopped after 5 minutes, before any bank result)

The population result showed weak_beginner at -0.05 against the fair oracle's +0.38, in a single-program field
where the two oracles should differ only by learned state. Cause, a bug in both oracles, not a modelling choice:
weak:beginner draws its mode and bet size from its RNG when each hand starts (baitswitch draws its phase length
the same way). (a) The frozen fair oracle copied the opponent AFTER that draw, so it knew this hand's random mode:
private random state, which the fair-oracle rules exclude. (b) The frozen population oracle instantiated each
program from the same RNG state every hand, so it modelled the beginner as one fixed mode and size.
Fixes (poker/agents/w4_bank.py; w4_fair.py untouched, so the frozen arms stay reproducible):
- `w4fair2` (FairOracleV2): copies taken from the opponent's state when its previous hand ended, hand start re-run
  under fresh randomness. Identical play to w4fair on a field with no start-of-hand draws (checked, dev 385
  weak_station: same results), differs on beginner.
- `w4pop2:<field>` (PopulationOracleV2): programs with start-of-hand draws enter as 6 independent draws.
- `w4bank` gets the same treatment (6 draws at decisions; fresh randomness before every identity replay).
Leak audits pass for w4fair2 and w4bank. Added arms on 9970, 50 blocks: fair2 and pop2 on weak_beginner,
weak_mixed and deceptive (the fields with such programs); then bank on all 10 fields. Reported beside the frozen
arms, never instead of them: fields without these programs are unchanged by construction.
