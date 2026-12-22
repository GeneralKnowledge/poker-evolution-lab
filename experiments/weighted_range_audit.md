# Weighted-range v2, step 1: audit of the current weighted range

User, 22 Dec 11:10: find out precisely why the current model fails before writing a new one. Status:
**exploratory audit** (dev seeds 75 Level 1 fields, 76 m5, 77 m7; 10 blocks each; L1.1 in slot 0, models only
observe). Tool: `research/range_audit.py` (checked to rebuild exactly the ranges `poker/reads` builds). Every
variant is scored on the same snapshots. Score = mean −log p(true holding) at slot 0's post-flop decisions;
uniform ≈ 6.95 nats; below uniform = better. Intervals are over tournament blocks.

Nothing here is accepted. Variants were compared on the seeds they were measured on; any parameter suggested
below must be re-tested on held-out opponents and fresh seeds.

## Headline (variant minus uniform, nats)
| Variant | Level 1 fields | m5 (adversarial) | m7 (human-like) |
|---|---|---|---|
| current | −0.55 [−0.65, −0.46] | −0.02 [−0.12, +0.08] | −0.13 [−0.24, −0.03] |
| population stats instead of the player's | −0.50 | −0.04 | −0.13 |
| no pre-flop updates | +0.01 | −0.08 | +0.23 |
| no post-flop updates | −0.59 | +0.08 | −0.32 |
| softer likelihoods (tau ×2) | −0.59 [−0.65, −0.53] | −0.27 [−0.33, −0.20] | −0.36 [−0.43, −0.30] |
| sharper likelihoods (tau ×½) | −0.30 | +0.28 | +0.23 |
| 5% action floor | −0.52 | −0.16 | −0.15 |
| 5% prediction floor | −0.59 | −0.10 | −0.20 |
| draw-aware strength | −0.56 | −0.03 | −0.13 |
| draws + tau ×2 | −0.59 | −0.26 | −0.36 |

Credible-set coverage (how often the true hand is inside the belief's 50 / 80 / 95% set; nominal = 0.50 / 0.80
/ 0.95): current L1 0.43 / 0.71 / 0.89, m5 0.28 / 0.52 / 0.80, m7 0.31 / 0.59 / 0.84. With tau ×2: L1
0.60 / 0.85 / 0.95, m5 0.42 / 0.68 / 0.89, m7 0.46 / 0.76 / 0.92.

## Causes, in order of size
1. **Overconfident likelihoods (poor calibration).** The beliefs are too sure: the 95% set holds the true hand
   only 80-89% of the time. Softening the same likelihoods removes most of the failure to transfer (m5 −0.02 ->
   −0.27, m7 −0.13 -> −0.36) and brings coverage close to nominal. This is the largest single cause.
2. **Wrong post-flop action likelihoods.** Dropping post-flop updates altogether is better on L1 and m7, and the
   damage grows street by street (m7: flop −0.29, river −0.42 better without them). On m5, the true hand is
   badly under-weighted when it is a draw (+0.50 worse than uniform) or weak (+0.42): opponents bet and call
   with draws and air far more than the hand-written post-flop policy allows (it assumes bets mean made hands).
3. **Selection bias in the headline result.** The Level 1 gain comes from the weak-league bots, which choose
   actions from hand strength in the same way the model assumes (weak:fitfold −1.15, weak:passive −0.81). Against
   the other Level 1 opponents the current model is WORSE than uniform: aggressive +0.56, balanced +0.29,
   random +0.19, station +0.19, style:tight +0.18, tight +0.11. The "beats uniform on L1" result mostly measures
   how closely those bots' code matches the model's assumptions.
4. **Individual reads add little.** Replacing each player's counted tendencies with population averages changes
   the loss by at most 0.05 nats. On m5 the model gets worse as it sees more of a player (60+ hands: +0.18 vs
   uniform), so the counted tendencies steer it wrong against adaptive and sizing opponents.
5. **Pre-flop updates carry the gain** on L1 and m7 (removing them loses 0.57 and 0.36); on m5 they hurt
   slightly.
6. **Missing draw equity is not a main cause** at this level: the draw-aware strength changes the loss by
   ≤ 0.01. Draws matter through cause 2 (who bets them), not through the strength scale.

Related, separate component: the reference's OWN range belief (the "widths" used for its equity) is far worse
than uniform on every field set in bench v1: 7.47 (L1), 8.92 (m5), 8.78 (m7) vs 6.95. The P7 self-play lab
independently found the reference overestimating its all-in call equity (stated 0.5-0.75 vs about 0.3 true).
Both point at the reference's equity ranges, not the observer studied here; out of scope while L1.1 is frozen,
but a natural later candidate.

## Proposed weighted-range v2 (for the user's go)
Arms, all with the same scoring, on identical snapshots:
- U uniform; C current (control).
- P position-conditioned pre-flop ranges (opening/calling width by position and depth), no post-flop updates.
- S style-conditioned: P plus the player's counted tendencies, shrunk to the population until evidence is strong.
- A action-conditioned: S plus post-flop updates with a likelihood that keeps explicit mass for bluffs, draws
  and slow-plays, with a calibrated temperature per street.
- K combined with uncertainty: A mixed with P by a weight that grows with evidence (a robust fallback that can
  never be much worse than P).
Parameters (temperatures, bluff/draw mass, shrinkage) fitted only on a TRAIN population and dev seeds.

Held-out evaluation (to pre-register and freeze before use): opponent types never used for fitting (m7
human-like and the m5 adaptive/sizer/randomiser group held out entirely), fresh seeds. Exit condition: the chosen
arm beats uniform AND the current model on every held-out field set (upper 95% bound of the difference < 0),
coverage of the 80% and 95% sets within 5 points of nominal, and no held-out opponent type worse than uniform by
more than 0.1 nats. Board texture, pot odds and effective stack are recorded per snapshot so results can be
split by them.
