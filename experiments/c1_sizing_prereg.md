# C1 balanced sizing: pre-registration (DRAFT, dev stage; freeze before any confirm seed)

Grand plan: serves **M1** (Level 1 contract probe P1) and **M2** (adversarial gate, exploiter X1). Decided by
the user on 21 Dec 19:27 (stream C of https://claude.ai/artifact/CC8SQ7Lkz1JA1QMqD6WrT9).

**Evidence for doing it now.** Reference dev 45: P1 fails (half-pot bets 52% weak vs 12% base; excess 0.40
[0.39, 0.42]); X1 size reader +96/+99 bb/100 heads-up cash (monitor 4610/4611); SNG exploiter table pending.

**Candidate.** `e1b_hu_bal[:size]` (poker/agents/l1_sizing.py): the reference with one change, the size of a
first post-flop bet no longer depends on value vs bluff (all-in below SPR 1.2, else `size` x pot). Calls,
raises, folds, preflop and the over-fold leak P3 are untouched (P3 belongs to the ranges gate, M3/M4:
the prediction bench smoke shows the reference's ranges hold the true hand only 62-74% of the time).

**Dev screen (seed 50, dev; 100 blocks per field).** Arms: size 0.5, 0.75, 1.0 vs the reference, each through
`research/level1_gate.py --mode candidate`, `research/leak_probes.py` (bounds) and the exploiter tables
(cash `exploiter_eval.py` monitor 4612/4613; SNG `exploiter_sng.py` monitor 4622). Selection rule, fixed now:
among arms whose P1 upper bound is <= 0.10 in every tested bin, the one with the highest pooled payout vs the
reference; if none passes P1, report and stop.

**Confirmation (after freezing this file; fresh seed 9906, 600 blocks per field).**
1. M1 (agent mode, comparator E1-A): every check in `level1_gate.py --mode agent` (payout lower bound > 1.0 every
   field; pooled payout and chip EV above E1-A; every field non-inferior 0.05; P1-P3 on upper bounds; powered
   slices).
2. Candidate vs reference (candidate mode): non-inferior on the Level 1 margins; probes non-inferior (0.02).
3. M2 gate (adversarial_gate_spec.md + amendment 1): P1 passes absolutely and X1's edge falls (upper bound of the
   change < 0); every exploiter non-inferior (10 bb/100); absolute ceiling; SNG exploiter table.
Expected outcome stated in advance: P3 still fails (not addressed), so M1 is **not** expected to pass from C1
alone; C1 is adopted as the new reference only if 2 and the sizing parts of 3 pass.
