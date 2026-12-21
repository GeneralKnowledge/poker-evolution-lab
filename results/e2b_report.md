# E2-B: opponent identification and confidence calibration: result (seeds 9900/9901)

Prereg `experiments/e2b_identify_prereg.md` (e7d83de). 200 eval tables (1,000 opponents per checkpoint),
classifier fitted on train seeds only (tau = 0.6 from train seed 10003). Data `results/e2b_confirm.json`.

| Hands observed | 10 | 20 | 50 | 100 | 200 | 300 |
|---|---|---|---|---|---|---|
| type accuracy (15 types) | 0.36 | 0.45 | 0.55 | 0.65 | 0.71 | 0.74 |
| family accuracy (4) | 0.56 | 0.65 | 0.76 | 0.81 | 0.86 | 0.88 |
| mean confidence | 0.35 | 0.43 | 0.56 | 0.63 | 0.70 | 0.73 |
| ECE, Bayes | 0.022 | 0.028 | 0.027 | 0.024 | 0.015 | 0.022 |
| ECE, plug-in baseline | 0.118 | 0.105 | 0.142 | 0.148 | 0.169 | 0.157 |
| open set: share > 0.9 sure | 0.28 | 0.32 | 0.42 | 0.47 | 0.44 | 0.38 |

1. **Calibrated on known types: PASS** (ECE <= 0.028 at every checkpoint vs bar 0.05).
2. **Better calibrated than the plug-in model: PASS** at every checkpoint (plug-in is 0.89 sure at 0.73
   accuracy by hand 300: point estimates without spread are overconfident).
3. **Speed**: family >= 0.75 by hand 50; family >= 0.75 and type >= 0.60 by hand 100. In a 70-120-hand
   SNG that means "roughly which family" before the bubble, rarely the exact type.
4. **Knows what it doesn't know: FAIL.** Up to 47% of never-seen opponents get > 0.9 confidence.
   By type: baitswitch 87-100% (its station and maniac phases each look exactly like a known type),
   showbluffer up to 78% at hand 100, novel profile up to 25%, profile:switch up to 10%.

Confusions at 300 hands: soft fixtures, the station profile and `aggressive` ~100%; value bettor vs
bluffer are well separated (bluffer read as value 1/66); the competent regulars (style:adaptive,
style:positional, style:bluffer, E1-A) are mostly confused with each other (21-35% correct) -> they play
too alike for these counts to separate.

## Meaning for the agent
- Calibrated beliefs over *known* types are achievable from simple counts; the bot can say "probably a
  tight value player, 60%" honestly.
- It cannot yet tell when a player fits *none* of its types or is switching: it then becomes confidently
  wrong. That is the gap to close before beliefs drive bigger decisions: a model-fit check (how surprising
  the observations are under the best type) and change detection, which are E2-C's subject.
Cash 100 bb sessions; SNG not measured.
