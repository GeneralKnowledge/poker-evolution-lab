# RP1 dev results (exploratory; seeds 360 and 361)

Estimators and parameters: research/aivat.py (PARAMS frozen before these numbers were seen).
Variance ratio = var(raw block values) / var(estimator block values) = effective sample-size multiplier;
interval width shrinks by its square root. All against the lab's existing paired design.

## Cross-play 3v3 (seed 360, 15 blocks per pair, 45 pairs; results/rp1/dev360.json)

| Estimator | Cells: median variance ratio [IQR] | Width ratio | Aggregates S_i: median variance ratio | Shift z SD (cells / aggregates) |
| --- | --- | --- | --- | --- |
| allin | 1.82 [1.22, 2.54] | 1.35 | 1.58 | 1.20 / 1.16 |
| board | 2.56 [1.76, 3.33] | 1.60 | 1.92 | 1.19 / 1.39 |
| deal | 2.73 [1.87, 3.53] | 1.65 | 1.91 | 1.20 / 1.41 |

## Level 1 gate pair, L1.1 vs E1-A on the nine fields (seed 361, 20 blocks; results/rp1/gate361.json)

| Estimator | Pooled diff (buy-ins) | Pooled variance ratio | Fields: median variance ratio | Pooled shift z |
| --- | --- | --- | --- | --- |
| raw | +0.266 +- 0.058 | 1 | 1 | - |
| allin | +0.228 +- 0.047 | 1.48 | 1.33 | -2.12 |
| board | +0.233 +- 0.036 | 2.61 | 1.92 | -1.80 |
| deal | +0.231 +- 0.035 | 2.78 | 2.03 | -1.85 |

## Bias check

Over all 37,260 entrant-tournaments, the mean correction is 0.0000 (allin), -0.0005 (board), 0.0000 (deal).
Per-agent means show a few |z| near 3 when rows are treated as independent, but the six rotations of a block share
their cards, so those z-scores are overstated; the block-level agreement test in the prereg is the real check.

## Cost

About 1.3 s of CPU per tournament for all three corrections (roughly the cost of playing it again).
