# Change detection v2: frozen held-out result (seed 9915, 22 Dec, user go 14:48)

Pre-registration: experiments/change_v2_prereg.md (frozen 58b28eb). One run, frozen code, context table and
thresholds (v2 16, existing detector z 3.1). Outputs results/change_v2_heldout_9915_collect.json and
results/change_v2_heldout_9915.json. 319 judged changer-twin pairs: tight <-> mathematical (never used in dev),
persistent shifts and 40-hand episodes, onsets 50 / 120 / 200, every changer and twin carrying the same random
trait mix (tilt and fear states included).

## Gates
| Gate | Result | Threshold | |
|---|---|---|---|
| G1 v2 - existing excess | +0.057 [-0.003, +0.122] | lower bound >= -0.05 | PASS |
| G2 v2 excess over twin | 0.085 [0.028, 0.138] | lower bound > 0 | PASS |
| G3 late + heads-up / early false alarms | 0.80 (0.21 / 0.26 per 100) | <= 1.5 | PASS |
| G4 false alarms on unchanged players | 0.237 per 100 hands | <= 0.30 | PASS |

**Read this first (user, 15:06): a LOW-SENSITIVITY observer, not a reliable change alarm.** It detects 21% of
large changes within 60 hands (unchanged twin 12.5%), almost only early in a player's history (onset 200: no
excess at all), and when it detects it is slower than the existing detector (median 34 vs 20 hands). Tilt
states remain an unresolved, separate problem. Its strength is that false alarms do not follow tournament stage.

**Verdict: ACCEPTED under the narrower claim** (milestone 4, observer only): v2's false alarms do not depend
on tournament stage, and its detection of large changes is not worse than the existing detector's at the same
false-alarm rate. No claim of better or earlier detection; v2 reports a behaviour change, never its cause.

## Also reported (not gated)
- Existing detector on the same pairs: excess 0.028 [-0.028, +0.085] (not above chance), stage ratio 1.93
  (0.17 early, 0.34 late + heads-up per 100), false alarms 0.252 per 100.
- Absolute detection is low: v2 21% within 60 hands vs 12.5% for the unchanged twin. Detection comes almost
  entirely from early changes (onset 50: excess 0.14; onset 120: 0.03; onset 200: 0.00, n 36); late in a 5-SNG
  history the evidence ceiling from the audit dominates.
- Median delay 34 hands (existing 20).
- Tilt-prone stationary player: 0.16 alarms per 100 inside loss windows vs 0.14 outside (existing 0.19 / 0.14):
  temporary tilt states are not read as player changes, and are not detected as states either.
