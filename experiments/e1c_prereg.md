# E1-C: integrated tournament baseline (pre-registration)

Frozen 2026-12-21 before confirmation seed 9902 is used. User direction 11:53Z: make E1-C (E1-B + heads-up fix +
ICM0) the next frozen reference, compared with each of its parts; 11:57Z: add a Weak Player League.

## Agents (no retuning; all parts frozen as merged into their branches)
- E1-A `mathematical` (frozen incumbent, control) | HU-fix `e1a_hu` (E1-A + heads-up seat fix)
- E1-B `e1b:conf,0.4` (PR 17) | ICM0 `icm0` (PR 2) | ICM0+HU `icm0_hu`
- E1-B+HU `e1b_hu` (E1-B + fix, no ICM layer) | **E1-C** `e1c` (E1-B + fix + ICM0)
Code `poker/agents/e1c.py`; tests `tests/test_e1c.py` (fix is a no-op at six players; E1-C = E1-B in cash).

## Fields (six-entrant SNG, standard config, every agent fresh per tournament, slot 0 rotated over 6 seats)
- original: soft (E1 table), competent (five styles), deceptive (value/bluffer/switcher/baitswitch/showbluffer)
- Weak Player League (`poker/agents/weak_league.py`, frozen before any evaluation): five tables of one profile
  each (station, passive, lag, fitfold, beginner) and one mixed table (one of each).

## Dev screen (EXPLORATORY, dev seed 43, 100 blocks = 600 SNGs per arm and field; results/e1c_screen_43.json)
Payout return vs E1-A: heads-up fix alone +0.05 to +0.14 in every field. E1-C largest at competent (+0.41) but
ICM0 hurts in deceptive (ICM0 -0.07; E1-C 0.20 below E1-B+HU) and fit-or-fold (E1-C 0.35 below E1-B+HU).
E1-B+HU is ahead of E1-C in 7 of 9 fields. The screen therefore names two candidates for the reference.

## Confirmation
`python research/e1c_sng.py --seed 9902 --blocks 200 --confirm --out results/e1c_confirm_9902.json`
(1,200 SNGs per arm and field), then `python research/e1c_report.py results/e1c_confirm_9902.json`.

Decision rule (`research/e1c_report.py`), payout return per buy-in:
1. Pooled effect = 0.5 x mean over the 3 original fields + 0.5 x mean over the 6 league fields.
2. A candidate (E1-C, E1-B+HU) is **eligible** if its pooled gain over E1-A has lower 95% bound > 0 and it has no
   Holm-significant (5%) loss in any field against E1-A or any of its own parts (E1-C: HU-fix, E1-B, ICM0;
   E1-B+HU: HU-fix, E1-B).
3. Both eligible -> reference = E1-C if pooled (E1-C - E1-B+HU) >= 0, else E1-B+HU. One eligible -> that one.
   Neither -> E1-A stays the reference and the result is reported as not demonstrated.
4. Reported separately, not part of the rule: chip results by position, stack depth and stage; learning curves;
   per-field contrasts; ICM0's own field effects. A field loss of the chosen reference is reported as a known leak.
No retuning after the confirmation run. Exploitability of the reference is the next gate (not measured here).
