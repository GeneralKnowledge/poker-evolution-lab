# E2-C status: PARKED at the development stage (2026-12-21)

Parked by the user's decision to audit the whole engine before choosing the next major investment.
Nothing here is confirmed; no prereg is frozen and no confirmation seed was used.

Built: `poker/agents/e2c_opponents.py` (5 dev + 5 confirm unseen stationary types; abrupt, alternating,
drift, noisy and deceptive-burst scenarios, dev and confirm variants; ground truth in `.label`),
`poker/agents/e2c.py` (TypeModel = E2-B types + broad "other" hypothesis; Tracker = recent-window vs
long-term G-test with reset; E2CAgent = E1-B whose call deviation is withdrawn for unknown players and whose
stats reset on a change alarm), `research/e2c_detect.py`.

Dev result (EXPLORATORY, monitor seeds 4540/4541, `results/e2c_dev_4540_4541.json`; chosen pi_other 0.2,
window 30, h 4.0 -> `results/e2c_typemodel_dev.json`):
- Abrupt station<->maniac change: detected 100% within 100 hands, median 21 hands; reclassified in a
  median 30 hands vs 140 for the cumulative E2-B reference. False alarms 0.04/100 hands on stationary
  known types, 0.05 noisy, 0.03 burst-deceptive. Alternating: 93% detected, median 24.
- Gradual drift (station -> aggbal over 150 hands): 89% detected, median 103 hands after drift start.
- Open set: overconfidence on unseen types largely removed (share > 0.9 sure at 300 hands 0.51 -> 0.06;
  open-set ECE 0.30 -> 0.09) at 1-5% false "unknown" on known types, but unknown recall is only
  0.33 at 100 hands / 0.49 at 300 (one dev type 99%, others 3-25%: they play close to known types).
  Adding a best-type typicality threshold gave no extra recall on dev.
- SNG decision effect of E2CAgent: not run.
Caveat: the dev station<->maniac contrast is large; subtler changes (confirm drift value -> bluffer) untested.
