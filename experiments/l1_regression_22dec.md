# Level 1 regression, both reference versions (22 Dec, user 11:10)

Code ce23647 (clean checkout, provenance recorded in each result). Dev seeds 73 (gate) and 74 (dry run).

| | L1.0 `e1b_hu` | L1.1 `e1b_hu_sc` | L1.0 on seed 46 (21 Dec) |
|---|---|---|---|
| Payout vs mathematical, pooled | +0.196 [+0.171, +0.220] | +0.193 [+0.168, +0.218] | +0.201 [+0.173, +0.229] |
| Chips vs mathematical (bb/SNG) | +5.7 [+4.7, +6.7] | +5.5 [+4.5, +6.5] | |
| Above break-even in every field | yes | yes | yes |
| Non-inferior in every field | yes | yes | yes |
| Probes P1/P3 | fail | fail | fail |
| Powered slices | 6 flagged | 4 flagged | flagged |

Both versions behave as recorded: the same pattern of passes and known failures as the 21 Dec reference run.
Supervisor dry run on L1.1 (seed 74): D1-D6 all pass.
Test suite: 129 passed, 3 skipped. The two modules that need `compression_core` (not installable on this
machine) were not run here; CI runs them on every push.
Reused comparator histories (mathematical) were accepted by the new provenance check (sidecars present, code
hash matching).
