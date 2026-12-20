# P1.1 external baseline vs SHARINGAN B-local (pre-registration, FROZEN before any run)

Written 2026-12-20 ~10:45Z. Plan: `docs/plan_poker_intelligence.md` (P1). B-local is the measured external
opponent; nothing here is claimed about larger SHARINGAN checkpoints.

- Subjects (frozen): E1-A (`mathematical`), PPO s48 (`neural:training/checkpoints/ppo_s48.npz`), router fallback
  (`fallback:8090,router,results/fallback_router.json`).
- Reference: SHARINGAN B-local (`sharingan:8090`, local server, `--no-search`, blueprint B-local-2e10, sha as in
  `results/sharingan_stage1_8090.json`).
- Design: subject and SHARINGAN each sit in slot 0 of the same lineup on the same seeded decks with all 6 seat
  rotations; effect = subject minus SHARINGAN, all-in adjusted bb/100, paired per deck block.
- Tables: soft, styles, adversarial (as in `research/compare_challengers.py`), 5xE1-A, 5xSHARINGAN.
- Seeds: confirmation seeds 487, 488, 489 (recorded in `experience/seeds.py`), 1000 decks per lineup per seed.
- Rule per subject: "stronger than SHARINGAN B-local" if the pooled 95% interval is above 0 and SHARINGAN has no
  Holm-significant table win; "weaker" symmetrically; otherwise "no established difference". Per-table effects
  are always reported; a table is called only if Holm-significant.
- Reproducibility check (part of the gate): the 5xSHARINGAN table for E1-A on seed 487 is re-run on the first 50
  decks with 1 worker and with 4 workers; the per-block results must be identical.
- Adapter health: server log error lines and adapter fallbacks are reported; any fallback is listed.
- Not a promotion gate for anything; it freezes the external benchmark numbers.
