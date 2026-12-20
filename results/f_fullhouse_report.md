# Fullhouse Bot reproduction: F0-F2 (EXPLORATORY)

External code: advitrocks9/fullhouse-bot @ e504793 (MIT, vendored engine MIT), weights v17 shipped in repo (590 KB). Run on cloud CPU (4 vCPU, 16 GB) with the user's go of 2026-12-20 21:44Z. Nothing here is a confirmation result.

## F0: adapter + match in our harness (monitor seeds 4400/4401, 400 decks)
- Adapter (`poker/agents/fullhouse.py`, spec `fullhouse`) builds Fullhouse's request from our Obs only. Parity vs Fullhouse's own engine: 3,159/3,163 decisions identical features + action mask (99.87%; 4 differ at street transitions). 0 runtime fallbacks in 1,476 decisions.
- Fullhouse minus E1-A (bb/100): soft -416/-363, styles -5/-9, adversarial -350/-425, 5xE1-A +5/-6, pooled -237 [-270,-205]. Pooled vs PPO s48 -662 [-714,-611], vs router -246 [-281,-212].
- Reading: it ties E1-A at competent tables and loses heavily where value is in exploiting weak players (fold-to-bet .73 at soft table). Its 5-action menu + no opponent model fit that.

## F1: their benchmark (their engine, their pool, 1000 matches)
- +20.12 [16.24, 24.00] chip delta per hand x100 vs claimed +22.41 [19.61, 25.21]: REPRODUCED within CI. Win 37.4%, bust 62.2%, avg finish 1.9. `results/f1_fullhouse_bench.json`.

## F2: training-speed probe (their `training.train`, CPU)
- Traversals: ~380-600 trav/s on 4 workers (2 iter x 4k).
- Network training: 500 steps at batch 8192 ~ 22 s -> ~0.045 s/step -> 10k steps ~ 7.5 min per iteration.
- Default recipe (250 it x 100k trav + 10k steps): ~250 x (200 s + 450 s) ~ 45 h cloud CPU. README 30k-trav variant ~ 35 h. Default buffers (5M x 6 advantage + strategy) ~7+ GB RAM, tight on 16 GB.
- Conclusion: full reproduction training does not fit a sensible cloud-CPU window; a quarter-size run (~60 it) ~ 11 h. A GPU run would cut the training-step share (most of the time) but needs the user's go.
