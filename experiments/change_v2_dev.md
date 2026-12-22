# Change detection v2: dev results (before any pre-registration is frozen)

Code poker/reads/change_v2.py (joint generalised likelihood ratio over VPIP, pre-flop raise, fold to a post-flop
bet and post-flop aggression, each judged against its context-expected rate; best change point in the last 60
hands; no cause named), driver research/change_v2.py. Context table results/change_v2_context.json (dev 92).
Thresholds calibrated on dev 94 to about 0.2 alarms per 100 stationary-twin hands: v2 threshold 16 (0.18), the
existing detector z 3.1 (0.17). Evaluated on dev 95 (results/change_v2_dev_95.json): 303 changer-twin pairs,
tight <-> aggressive shifts and 30-hand episodes, a detection counts within 60 hands.

| | v2 | existing (z 3.1) |
|---|---|---|
| detected / twin in same hands | 0.294 / 0.135 | 0.241 / 0.116 |
| excess over twin [95% CI] | 0.158 [0.099, 0.218] | 0.125 [0.066, 0.185] |
| v2 - existing excess | [-0.04, +0.10] (not significant) | |
| stationary alarms per 100 hands | 0.215 | 0.196 |
| early / late + heads-up alarms per 100 | 0.21 / 0.22 (ratio 1.09) | 0.11 / 0.29 (ratio 2.58) |
| median delay (hands) | 29 | 19 |
| tilt-prone player, in / outside loss windows | 0.14 / 0.11 | 0.15 / 0.12 |

Tuning on dev 94 (horizon 45 / 60 / 90, minimum segment 8 / 15) moved excess by at most +/-0.03 at matched false
alarms; on dev 94 itself v2 and the existing detector were equal (0.18-0.19 vs 0.17).

Reading: at the same false-alarm rate v2 does NOT detect large changes more often or earlier than the existing
detector (slightly more, slower, interval includes zero). What it does change is WHERE its false alarms fall:
the existing detector's alarms on unchanged players are 2.6x more frequent late and heads-up (stage read as
change); v2's are flat across stages.
