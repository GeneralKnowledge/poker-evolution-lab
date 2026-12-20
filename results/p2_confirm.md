# P2 confirmation result (prereg experiments/p2_confirm_prereg.md, frozen 3865f0b)

Tuning: train3 (48 sessions, learned agents included). Confirmation: 96 sessions on confirm seeds 490-497,
switching patterns not seen in tuning. Tuned values re-derived and match the freeze (k 5, forgetting off,
hazard 1/1000, LR threshold 10, change-point threshold 0.4).

| | result | verdict (Holm) |
|---|---|---|
| C1 per-opponent model beats population, hands 20-100 | +0.031 log loss [+0.026, +0.035], 538 opponents | CONFIRMED |
| C2 change-point beats per-opponent model, 100 hands after an abrupt change | +0.0071 [+0.0028, +0.0114], 64 changes, p 0.0013 | CONFIRMED |
| C3 change-point detects abrupt changes within 50 hands more often than LR | 5/64 vs 7/64 (4 vs 6 discordant), p 0.75 | NOT DEMONSTRATED |

False alarms per 1000 quiet player-hands: LR 0.61, change point 1.02 (both within the 2.0 limit).

Secondary (no claims):
- Gain vs population by hands seen (individual / change-point): 0-20 +0.037/+0.036, 20-100 +0.054/+0.058,
  100-200 +0.060/+0.058, 200-500 +0.068/+0.066, 500-2000 +0.081/+0.076, 2000+ +0.085/+0.080.
- After-change log loss (pop / individual / change-point): gradual .626/.601/.601, abrupt_late .627/.622/.615,
  repeated_fast .617/.590/.592.
- Detection (LR | change point): abrupt_late 43/64 median 148, 16 within 100 | 34/64 median 415, 9 within 100;
  gradual 58/64 median 414 | 48/64 median 557; repeated_fast 160/842 median 112 | 152/841 median 103.
- Calibration ECE: population 0.002, individual 0.003, change-point 0.008. Forgetting (decay) again tuned off.

Reading: the change-point model adapts its *predictions* faster after an abrupt switch, but as an *alarm* it is no
faster than the likelihood-ratio detector at the tuned false-alarm rate. Detection is still slow for both
(median delays 100-560 hands); fast detection remains open.
