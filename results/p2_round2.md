# P2 round 2: switchers in tuning, change-point model, detection delay (EXPLORATORY)

Data: tuning = 48 sessions on train seeds 20,100,000+ (3 genomes, 3 switchers: abrupt and repeated).
Evaluation = 48 sessions on monitor seeds 7200-7247 (2 genomes, 2 switchers with *different* patterns:
gradual, abrupt_late (change at hand 1600-2400), repeated_fast (period 150-300), 2 learned agents
incl. PPO s48 and the router). 3000 hands per session. Held-out seeds and styles not used.
Everything is tuned on the tuning sessions only (k, decay, hazard, detector thresholds at <= 1 false
alarm per 1000 quiet player-hands).

## Prediction (log loss, lower is better)
Tuned: k = 50, decay = 1.0 (forgetting chose "off" again even with switchers in tuning), hazard = 1/1000.

| hands seen | individual gain vs population | change-point gain vs population |
|---|---|---|
| 0-20 | +0.056 | +0.056 |
| 20-100 | +0.078 | +0.078 |
| 100-200 | +0.090 | +0.090 |
| 200-500 | +0.103 | +0.097 |
| 500-2000 | +0.118 | +0.107 |
| 2000+ | +0.123 | +0.111 |

Log loss in the 100 hands after a change: abrupt_late pop 0.5896, individual 0.5896, change-point 0.5864;
gradual 0.6061 / 0.5915 / 0.5916; repeated_fast 0.5916 / 0.5834 / 0.5848.
Calibration ECE: population 0.033, individual 0.009, change-point 0.010.

## Detection (patterns not seen in tuning)
| detector | false alarms /1000 quiet | abrupt_late detected (median delay, <=25/<=50/<=100) | gradual | repeated_fast |
|---|---|---|---|---|
| likelihood ratio (window 60, thr 3) | 0.83 | 23/32 (113; 2/7/11) | 29/32 (334; 0/0/4) | 103/431 (67; 10/35/64) |
| change point (P(change within 40 obs) > 0.1) | 4.93 | 21/32 (75; 7/9/12) | 14/32 (395; 1/1/3) | 30/431 (63.5; 6/12/17) |

False alarms by opponent (results/p2_round2_false_alarms_by_type.json): the change-point detector's excess comes
from the `baitswitch` agent (46 per 1000), whose strategy changes by design; on every other opponent it is 0-2.4
per 1000. The likelihood-ratio detector: baitswitch 4.7, others 0-0.7.
Tuning sessions contained no learned agents, so the false-alarm target did not transfer to them.

## Process note
The first evaluation (results/p2_reader_round2_grid1.json) used a change-point threshold grid starting at 0.3; its
lowest value already gave 0.007 false alarms per 1000 on tuning, so the detector almost never fired (2/32 abrupt).
The grid was widened down to 0.02 and the run repeated with the same data; the rule (most sensitive threshold
with <= 1 per 1000 on tuning) is unchanged. Because that change was made after seeing evaluation output, these
numbers are exploratory only; the confirmation must freeze the grid in advance.
Also fixed: evaluation switchers were labelled with their mechanism (abrupt/repeated) instead of the pattern
(abrupt_late/repeated_fast); labels corrected in the data, `mechanism` kept as a separate field.
