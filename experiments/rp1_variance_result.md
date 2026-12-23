# RP1 result: confirmation on seed 9920 (frozen prereg experiments/rp1_variance_prereg.md)

**All three estimators PASS both rules. Chosen estimator: `board`** (all-in expectation + board-card AIVAT):
the simplest one within 5% of the best median cell variance ratio (`deal` 2.56 vs `board` 2.55).

Data: 3v3 cross-play, roster v1, 45 pairs x 30 blocks; L1.1 vs E1-A on the nine Level 1 fields, 30 blocks.
Decision record: results/rp1/confirm9920_decision.json (research/rp1_decide.py); reports
results/rp1/confirm9920_crossplay.json, results/rp1/confirm9920_gate.json.

## A2 gain (variance ratio = effective sample-size multiplier; interval width shrinks by its square root)

| Estimator | Cells median [IQR] | Aggregates median | Gate pooled |
| --- | --- | --- | --- |
| allin | 1.72 [1.52, 1.99] | 1.67 | 1.24 |
| board | 2.55 [1.93, 3.17] | 2.37 | 1.76 |
| deal | 2.56 [1.98, 3.24] | 2.41 | 1.84 |

## A1 agreement (corrected minus raw, z over blocks)

| Estimator | Cell z SD | Max cell abs z | Max aggregate abs z | Gate pooled z |
| --- | --- | --- | --- | --- |
| allin | 0.95 | 3.59 | 1.29 | -0.03 |
| board | 0.94 | 2.87 | 1.39 | +0.96 |
| deal | 0.94 | 2.85 | 1.31 | +0.87 |

Gate pooled L1.1 - E1-A: raw +0.215 +- 0.058, board +0.230 +- 0.044, deal +0.229 +- 0.043 buy-ins.

## What it means

- Against the design we already use, chance-node AIVAT is worth about 2.4-2.5x as many blocks in cross-play
  and about 1.8x in a Level 1 gate comparison. All-in expectation alone gives 1.7x and 1.2x.
- Hole-deal corrections add almost nothing on top of board corrections, because every arm already plays the
  same deals.
- Costs about 1.3 s of CPU per tournament, about as much as playing it.
- Only the chance-node half of AIVAT; action-node terms need agents' action probabilities (not exposed).
- Methodology only: no agent changed, nothing promoted. Instrument B will use `board` as its primary statistic
  with raw beside it. Other threads may report it beside raw; it does not alter any prereg already frozen.

Side observation (not a test of anything): on this fresh seed the SNG-T1 policies again lead the 3v3 roster
(T1-icm +0.21 +- 0.03 per seat with `board`, L1.1 +0.04 +- 0.02). B's own frozen run (seed 9921) is the test.
