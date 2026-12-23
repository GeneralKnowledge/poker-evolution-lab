# Instrument B: frozen-agent cross-play ranking (pre-registration, FROZEN before seed 9921 is played)

Diagnostic only. Nothing here promotes an agent or changes L1.1 (user, 23 Dec 09:06).

## Design

- Roster v1 (research/crossplay.py ROSTER_V1), ten frozen agents: L1.1 `e1b_hu_sc` (champion), L1.0 `e1b_hu`,
  E1-A `mathematical`, E1-B `e1b:conf,0.4`, ICM0 `icm0`, ICM0-chips `icm0_chips`, T1-icm and T1-payout
  (`sngnet:` checkpoints sng_t1_icm.npz / sng_t1_payout.npz, sha256 in the report), PPO-s48
  (`neural:ppo_s48.npz`), M2-aggressive `style:aggressive`.
- Every unordered pair plays three-against-three, alternating seats [i, j, i, j, i, j], standard SNG preset.
- Seed 9921 for every pair (the same card sequence per block in every cell); 60 blocks per pair; each block is
  played in all six seat rotations, so seat and position advantages cancel inside a block.
- Primary statistic: payout per seat with the RP1 `board` estimator (all-in expectation + board-card AIVAT,
  confirmed on seed 9920, experiments/rp1_variance_result.md). Raw payout is reported beside it in the same file.
  Intervals are over blocks.

## Outputs (results/crossplay/b_9921.json)

1. Matrix M_ij (payout per seat of i against j, minus 1) with 95% intervals; chips beside it.
2. Ranking by aggregate S_i = mean over j of M_ij, with bootstrap rank intervals (2,000 resamples of blocks,
   all cells resampled together) and P(rank 1).
3. Head to head against L1.1: M_{i,L1.1} for the nine others, Holm-adjusted over the nine (alpha 0.05). Flags:
   beats L1.1; loses to L1.1; beats L1.1 while ranking below it on S.
4. Cycles: triples whose three cells all have lower bounds above 0 (descriptive, unadjusted).
5. Maximum-entropy Nash of the meta-game and alpha-Rank (alpha 50, m 50): descriptive only.

## What may be claimed

- "A ranks above B" only where their 95% rank intervals do not overlap.
- "A beats L1.1 head to head" only with Holm p < 0.05.
- The question carried from the dev smoke (seed 360) and seen again on 9920: do T1-icm and T1-payout beat L1.1
  head to head? It is answered by item 3, inside the same Holm family; no extra test.
- These are results in 3v3 tables of the roster only. They say nothing about six-seat fields of other players,
  the Level 1 fields, or human play. A head-to-head win is not a promotion case.

## Known limitation, fixed before running

The board-card value W puts a player with nothing behind and no showdown share at 0 instead of their place
prize, so corrected team payouts need not sum to exactly six buy-ins (max block error 0.12 on 9920).
Corrections stay mean-zero, so the estimator stays unbiased; the matrix uses each side's own estimate.

## Reuse as a benchmark

A new agent joins by playing all ten roster agents on seed 9921, 60 blocks, same code; finished cells are
reused only if their provenance matches (the runner refuses otherwise). Histories are kept in project files.
