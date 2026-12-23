# Weighted-range v2: held-out result

Pre-registration `experiments/range_v2_prereg.md` (frozen f8c63b5). User go 22 Dec 12:08. Run from a clean
worktree at f8c63b5 (tables SHA-256 744880c9...). Confirmation seeds 9910 (m5 held-out fields) and 9911 (m7
human-like). Gates applied by `research/range_v2_decide.py` (written before the runs). Nothing tuned afterwards.

**Verdict: NOT ACCEPTED.** All four gates fail on at least one field set. The milestone-2 exit condition is not
met; the current model stays as it is and no range model is accepted.

Rows of held-out opponent types only (nats; negative = better than uniform):

| Gate | m5 (sizer, randomiser, adapter, mistake) | m7 (human-like) | Pass |
|---|---|---|---|
| G1 K − uniform, upper bound < 0 | −0.12 [−0.25, −0.001] | +0.00 [−0.12, +0.12] | no (m7) |
| G2 K − current, upper bound < 0 | −0.18 [−0.23, −0.12] | −0.03 [−0.11, +0.05] | no (m7) |
| G3 coverage 80% / 95% sets (75-85 / 90-100%) | pooled 60% / 83% | | no |
| G4 no held-out type > +0.10 | randomiser +0.28 | human +0.03 | no |

Other held-out types: adapter −0.06, sizer −0.12, mistake −0.25. Current model on the same rows: m5 +0.05,
m7 +0.03 (worse than uniform on both).

## What it shows (diagnosis, no changes made)
1. **Partial transfer to the adversarial bots.** On m5 v2 beats both uniform and the current model, and the gain
   grows street by street (flop −0.07, river −0.19). Fitting likelihoods from data helped there.
2. **No transfer to the human-like players.** On m7, v2 is no better than uniform. Its beliefs are still too
   confident (80% set holds the truth 58% of the time, 95% set 81%): tables fitted on bots are overconfident on
   a population that plays differently.
3. **The style layer hurts on humans.** On m7 the position-only arm P is the best arm (−0.11 vs uniform); adding
   the player's VPIP band (S) or post-flop tables (A) makes it worse, most clearly after 10-60 hands of a player
   (S +0.12 to +0.21 vs uniform). The human-like players' true hands are weak or drawing far more often than the
   tables expect (weak +0.54, draw +0.38 for K).
4. **A random player cannot be read,** and a confident model is punished for trying (+0.28).

The common cause is the same as in the audit, one level up: a model fitted on one population is too sure of
itself on a different one, and nothing in it notices that it is predicting a player badly.

## Possible next candidate (not started; needs the user's go and new seeds)
Self-checking uncertainty: for each opponent, measure from PUBLIC information how well the model has predicted
that player's own actions so far, and widen (temper toward the position-only prior or uniform) when it has
predicted them badly. A random or unfamiliar player would then be read cautiously, a familiar one sharply. It
would be fitted and tuned on the training population only and tested on new held-out seeds.
