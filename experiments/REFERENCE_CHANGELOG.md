# Level 1 reference changelog

Every version stays runnable under its own spec, unchanged (`tests/test_reference.py` pins each one's play).
Comparators in results are always named by exact spec; "the reference" in a result means the version it records
(`comparator_reference_version` in level1_gate output from 22 Dec, plus `provenance`: commit SHA, dirty flag and a SHA-256 of each version's source files). Code: `poker/reference.py`.

## L1.1 `e1b_hu_sc`, current since 2026-12-22 (user decision 10:58)
Change: single-opponent pre-flop shove response only. Facing one all-in pre-flop raise with nobody else in
voluntarily, the shover's range is the push/fold width for its depth and position, and the call is decided on
ICM equity (1,000 equity samples). Everything else is L1.0.
Evidence: frozen confirmation (prereg 49ba424, seeds 9908/9909, `experiments/c3_shove_response_result.md`):
ICM regret in the tested spot -0.0065 [-0.0081, -0.0048] (0.0193 -> 0.0129), replicating dev; clear mistakes
165 -> 76; payout non-inferior in all nine fields (pooled -0.0001 [-0.003, +0.003]); probes within ±0.002.
Promoted as a NARROW DECISION CORRECTION, not a strategic upgrade:
- No claim that the player is stronger overall: payout was non-inferior, not superior.
- P1 and P3 still fail in absolute terms (inherited from L1.0); promotion does not change that.
- Limitation: from the small blind, the big blind still to act is ignored.
- Monitoring item (not tuned): weak_lag / HJ slice -3.8 [-11.1, +3.4] bb/100.
The next strategic improvement needs its own frozen confirmation against L1.1.

## L1.0 `e1b_hu`, 2026-12-21: historical baseline, immutable
E1-B + heads-up seat fix (PR 24). All results before 22 Dec that say "the reference" mean L1.0.
