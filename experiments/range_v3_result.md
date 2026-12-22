# Range v3 (self-checking uncertainty): held-out result

Pre-registration `experiments/range_v3_prereg.md` (frozen 60f66e4). User go 22 Dec 12:27. Run from a clean
worktree at 60f66e4; confirmation seeds 9912 (m5 held-out fields) and 9913 (m7 human-like). Gates applied by
`research/range_v3_decide.py` (written before the runs). Nothing tuned afterwards.

**Verdict: ACCEPTED as the milestone-2 range model** (observer only; no playing-strength claim). Wording agreed
with the user (12:31): successful adaptation to previously observed failure populations on fresh confirmation
seeds, NOT independent evidence of generalisation to unknown opponents.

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

## Diagnostics requested by the user (12:31), `research/range_v3_diag.py`
Exact replays of the frozen runs (same code, seeds and settings) with extra logging; the verdict is unchanged.
Outputs `results/range_v3_diag_m5_9912.json`, `results/range_v3_diag_m7_9913.json`.

1. **Action prediction does not track holding prediction.** Per opponent per tournament (269 m5 / 286 m7
   instances), the rank correlation between "v3 predicts this player's actions better than a card-free
   baseline" and "v3 predicts this player's holdings better than uniform" is −0.09 (m5) and +0.01 (m7). Trust
   in the sharp read vs holding gain: +0.15 / +0.09. The self-check signal is weak evidence of range quality.
2. **On the human-like players v3 predicts actions no better than card-free** (+0.000 nats per action; the
   sharp read alone is worse, −0.04), yet its holdings are 0.27 nats better than uniform. So the holding gain
   there does not come from the self-check working; it comes from the mixture of tempers hedging the read.
   On m5 v3 predicts actions about 0.11-0.14 nats better than card-free for every type.
3. **Trust over a session.** Weights start near the prior and move after 10-30 hands. On m5 they move in sensible
   directions with experience: the randomiser's full-trust weight falls to 0.14 after 60+ hands, the mistake
   bot's rises to 0.75. On human-like players they barely move until 60+ hands (zero-trust weight then 0.24).
4. **Sharpness.** The 80% set holds on average 540 of ~1,050 live combos (51%), against 80% for a uniform
   belief; calibrated (80.2%) and about a third narrower than uniform. Useful but not sharp.

Implication: the accepted result is a robust, calibrated observer, but "self-checking" is not yet shown to be
the mechanism. The fixed-weight ablation (same tempers, no self-check) is the direct test and should come
before any claim that trust tracks reliability.

## Fixed-weight ablation (dev seed 85, training population; `research/range_v3_ablation.py`)
Same tempers and prior, weights never updated (no self-check) vs v3: difference −0.000 [−0.023, +0.022] nats;
coverage 80/95% sets 0.94/0.99 (fixed) vs 0.92/0.98 (v3). **The per-player self-check adds nothing measurable.**
The accepted v3 result is carried by the fixed mixture of tempers (a read that always keeps room for being
wrong). The model is accepted as is; the name "self-checking" overstates its mechanism. A reliability signal
that does track range quality remains an open research question (it would need a signal other than action
prediction, which the diagnostics show does not track holdings).

## Interpretation agreed with the user (22 Dec 12:49)
- Name: **fixed-mixture range observer** (accepted, frozen, observer status). "Self-checking" is retired as the
  explanation; per-player trust adaptation is kept in the code as an unproven experimental component.
- Three separate findings: (1) the mixture holds up on previously observed failure populations on fresh seeds;
  (2) action-prediction quality is not a useful proxy for holding-prediction quality; (3) per-player adaptation
  showed no incremental value (frozen-prior ablation: no loss difference, slightly better coverage frozen).
- Limits: the ablation used a dev seed and training opponents only. It does not show the fixed mixture alone would
  pass all four held-out gates on genuinely new populations; a future fresh-population test compares both variants.
- Trust weights must not be described as measuring reliability. The observer is not fed into L1.1 decisions without a
  separate strategy candidate and its own frozen evaluation.
- Open research question: what observable evidence predicts whether a holding range is accurate? Showdown hands are
  a candidate but are a selected sample (hands reaching showdown are not random); any estimator must model that
  selection, sample size and the conditions under which hands become visible. This does not block trait observer v2.
