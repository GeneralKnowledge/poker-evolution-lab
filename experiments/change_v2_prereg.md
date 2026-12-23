# Change detection v2: pre-registration (milestone 4). FROZEN 22 Dec before any held-out data was generated

Audit: experiments/change_audit.md. Dev results: experiments/change_v2_dev.md. User choices: large changes only,
judged as excess over the matched unchanged twin at a fixed false-alarm rate (card 13:53); the narrower claim
below (card 14:35), chosen after dev showed v2 does not detect more than the existing detector.

## Claim under test
v2's false alarms on unchanged players do not depend on tournament stage, while its detection of large
changes is not worse than the existing detector's at the same calibrated false-alarm rate. NO claim of better or
earlier detection. Observer only; no use in L1.1 decisions. v2 reports a behaviour change, never its cause.

## Frozen
- Code poker/reads/change_v2.py (horizon 60, step 5, minimum segment 8, minimum after 10), driver
  research/change_v2.py. Context table results/change_v2_context.json (dev 92), sha256 bfe535a6d97dd82746405c806be502cc2a83f80cdd2d7d1610309546ccc08b6e.
- Thresholds from the dev 94 calibration (target 0.2 alarms per 100 stationary-twin hands): v2 16, existing
  detector z 3.1; reused unchanged via --thresholds results/change_v2_dev_95.json.
- A detection counts within 60 hands after the change; chance = the matched twin alarming in the same hands.

## Held-out population (seed 9915, 250 groups, --heldout)
tight <-> mathematical (a large pair never used in dev), persistent shifts and 40-hand episodes, onsets 50 / 120
/ 200, and every changer and its twin carry the same random trait mix (tilt / fear states included), plus one
stationary tilt-prone player and one competent player per group; 5 standard SNGs.

## Gates
- G1 non-inferior detection: v2 excess minus existing excess, 95% paired bootstrap lower bound >= -0.05.
- G2 detection above chance: v2 excess lower bound > 0.
- G3 stage-flat false alarms: v2 alarms per 100 hands on twins, late + heads-up over early, ratio <= 1.5.
- G4 false-alarm level: v2 alarms on twins <= 0.30 per 100 hands (calibrated 0.2; traits now present).
Reported, not gated: the existing detector's stage ratio, delays, per kind and onset, the tilt-prone player's
alarms inside / outside its loss windows. Pass = all four. Fail = not accepted; no retuning on this seed.

## Commands
  collect --seed 9915 --groups 250 --heldout --out results/change_v2_heldout_9915_collect.json
  evaluate --context results/change_v2_context.json --thresholds results/change_v2_dev_95.json
           --input results/change_v2_heldout_9915_collect.json --reps 1000 --heldout --out results/change_v2_heldout_9915.json
