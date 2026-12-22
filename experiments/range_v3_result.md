# Range v3 (self-checking uncertainty): held-out result

Pre-registration `experiments/range_v3_prereg.md` (frozen 60f66e4). User go 22 Dec 12:27. Run from a clean
worktree at 60f66e4; confirmation seeds 9912 (m5 held-out fields) and 9913 (m7 human-like). Gates applied by
`research/range_v3_decide.py` (written before the runs). Nothing tuned afterwards.

**Verdict: ACCEPTED as the milestone-2 range model** (observer only; no playing-strength claim).

Held-out opponent types only (nats; negative = better):

| Gate | m5 (sizer, randomiser, adapter, mistake) | m7 (human-like) | Pass |
|---|---|---|---|
| G1 v3 − uniform | −0.28 [−0.34, −0.22] | −0.28 [−0.37, −0.20] | yes |
| G2 v3 − current | −0.37 [−0.46, −0.28] | −0.28 [−0.35, −0.21] | yes |
| G3 coverage 80% / 95% sets | pooled 80.2% / 94.9% | | yes |
| G4 worst held-out type | randomiser −0.14 | human −0.26 | yes |

Other types: adapter −0.29, mistake −0.29, sizer −0.27. For comparison on the same rows: current +0.10 / +0.04
vs uniform; v2 K −0.11 / −0.06. v3 is better on every street and at every amount of history with a player.

## Caveats
- The held-out types had been played once before (v2's held-out run) and v3 was designed after that failure;
  fresh seeds were used, but this is weaker evidence than a first look.
- The per-player weights stay fairly close to their prior on average (e.g. human 0.38 / 0.27 / 0.21 / 0.13 vs
  prior 0.4 / 0.3 / 0.2 / 0.1). Much of the gain may come from the MIXTURE of tempers itself (a read that keeps
  room for being wrong) rather than from per-player adaptation. An ablation with fixed weights (no self-check)
  on dev seeds would separate the two; not run.
- Observer only. Using these ranges in decisions is a separate candidate needing its own frozen confirmation
  against L1.1.
