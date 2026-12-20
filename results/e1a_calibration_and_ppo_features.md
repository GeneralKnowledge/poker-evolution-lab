# E1-A belief calibration and PPO s48 opponent features (EXPLORATORY, dev seeds 437-443)

## E1-A post-flop equity belief (research/e1a_narrowing.py)
6,526 (seed 437) and 6,541 (seed 438) E1-A post-flop decisions facing a bet, 4 tables. The offline rebuild of its
equity reproduces its recorded belief (bias +0.090 vs +0.091), so alternative models are compared on identical inputs.

| model (check seed 438) | mean bias | calibration error | bias when belief >= 0.5 |
|---|---|---|---|
| current E1-A | +0.096 | 0.109 | +0.222 |
| full narrowing (narrow 1) | +0.017 | 0.076 | +0.159 |
| range-conditioned threshold, narrow 1 | -0.031 | 0.080 | +0.118 |
| stronger raise narrowing (x0.6) | -0.08 to -0.11 | 0.09-0.11 | about 0 |
| calibration layer on current belief (decile shift, fit 437) | +0.011 | 0.016 | +0.039 |

No single narrowing strength fixes both ends: strong narrowing removes the over-optimism when E1-A thinks it is
ahead but makes it too pessimistic elsewhere. The error is state-dependent, so a calibration layer on top of the
belief (results/e1a_calibration.json; beliefs 0.5-0.8 are about 0.2-0.25 too high) fits far better on a fresh seed.

Calibrated E1-A (poker/agents/calibrated.py, spec `mathematical_cal`; frozen E1-A untouched) vs frozen E1-A,
paired, dev seeds 440-441, 1000 decks per table and seed (research/e1a_cal_match.py):
| table | bb/100 [95% CI] |
|---|---|
| styles | +62.9 [+43.5, +82.3] |
| 5xE1-A | +32.6 [+14.2, +51.0] |
| adversarial | -3.4 [-29.9, +23.2] |
| soft | -30.0 [-52.0, -8.1] |
| pooled | +15.5 [+4.6, +26.4] |
It helps exactly where the bias was large (competent tables) and costs on the soft table, where E1-A's beliefs were
already close to calibrated: one pooled calibration over-corrects there. Next step implied: condition the
calibration on the opponent model (who is betting), not one table for everyone. Exploratory; not a promotion.

## PPO s48 opponent features (research/ppo_opponent_features.py)
Logistic classifier on its 6 opponent features, weak (soft, adversarial) vs competent (styles, 5xE1-A), fit seed 442,
test seed 443: AUC 0.91 within the first 20 hands, 0.998 by 20-50 hands, 1.00 from 50 hands. Fold-to-bet alone
separates them (weak ~0.20 vs competent ~0.45 after 100 hands), aggression too (0.45 vs 0.65).
Together with the counterfactual replay (it bluffs more against higher fold-to-bet), PPO s48 both receives and uses
the right opponent information quickly on these tables. With post-flop-only bluffs (reliability map) its bluffs
fold out competent opponents above break-even (0.46-0.51 vs ~0.37), so bluffing is not its measured leak here;
folding too much is (fold regret 16-71 bb/100). Caveat: these tables differ grossly; subtle or switching opponents
(P2) are a harder test.
