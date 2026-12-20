# P2 confirmation: opponent reader and switch detection (pre-registration, FROZEN)

Status: FROZEN (this commit), before any confirmation session was generated or evaluated. No retuning after confirmation results; a failed hypothesis is reported as failed.

## Data
- Tuning: 48 sessions `train3`, train seeds 20,200,000-20,200,047, 3000 hands each. Composition matches the
  evaluation: 2 random genomes, 2 switchers with TUNING patterns (abrupt at 300-1500, repeated period 400-800),
  2 learned agents from {mathematical, baitswitch, showbluffer, PPO s48, router}.
- Confirmation: 96 sessions, confirm seeds 490-497 (12 sub-sessions each, deck offset 10,000 per sub-session),
  3000 hands. 2 genomes, 2 switchers with DIFFERENT patterns (gradual ramp 100-400 at 300-1500; abrupt_late at
  1600-2400; repeated_fast period 150-300), 2 learned agents. Held-out seeds/styles are not used.
- `baitswitch` changes strategy by design and has no ground-truth change times: its hands are neither quiet
  (no false alarms counted) nor scored changes. Decided after round 2 showed most change-point false alarms on it.

## Tuning (code: research/p2_reader.py at the freeze commit, grids fixed)
First half of tuning sessions fits the population model; second half picks k in {5,10,20,50,100}, decay in
{1,.999,.998,.995,.99}, hazard in {1/300,1/1000,1/3000,1/10000} by log loss, and each detector's most sensitive
threshold with <= 1 false alarm per 1000 quiet player-hands (LR grid 2..20, change-point grid 0.02..0.99).
Tuned values (from `train3`, deterministic; evaluate() re-derives them and the report checks they match):
k = 5, decay = 1.0 (forgetting off), hazard = 1/1000, likelihood-ratio threshold 10 (0.55 false alarms/1000 on
tuning), change-point threshold 0.4 (0.97/1000 on tuning).
Report: `python research/p2_confirm_report.py results/p2_confirm.json results/p2_confirm_report.json`.

## Primary hypotheses (Holm across the three, alpha 0.05 two-sided)
- C1: per-opponent model beats the population model early: mean per-opponent log-loss gain in hands 20-100
  > 0 (opponents = all non-baitswitch players; normal CI over opponents).
- C2: the change-point model predicts better than the per-opponent model in the 100 hands after an abrupt_late
  change: mean per-change log-loss difference (individual minus change-point) > 0.
- C3: the change-point detector detects abrupt_late changes within 50 hands more often than the likelihood-ratio
  detector: paired per change, exact McNemar (sign) test on discordant pairs.
  C3 counts only if BOTH detectors have <= 2 false alarms per 1000 quiet player-hands on confirmation; otherwise
  C3 = "not demonstrated (false-alarm target missed)".

## Always reported (secondary, no claims)
Gain by bin, by opponent type, after-change log loss per pattern, calibration ECE, detection counts and median
delay per pattern for both detectors, false alarms per opponent type, decay result.
