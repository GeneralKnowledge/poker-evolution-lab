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

## Amendment 1 (2026-12-21 12:5xZ, user review 12:43Z) -- REPLACES the confirmation and decision rule above
Why: the user asked for non-inferiority margins instead of "no significant loss", E1-C judged against E1-B + fix
(does ICM0 add value?), E1-B + fix as the provisional Level 1 reference, and league profiles visible with payout and
chip EV separately. The seed-9902 run had started under the old rule and its first table's arm returns had been seen,
so it was stopped and **seed 9902 is spent and not used**; the confirmation moves to fresh seed **9903**.

Run: `python research/e1c_sng.py --seed 9903 --blocks 300 --confirm --hist-dir /home/user/dis/e1c_9903 --out
results/e1c_confirm_9903.json` (arms E1-A, HU-fix, E1-B, ICM0, E1-B+HU, E1-C; ICM0+HU dropped; 1,800 SNGs per arm
and table, paired seats and cards), then `python research/e1c_report.py results/e1c_confirm_9903.json`.

Margin M = 0.05 buy-ins per tournament (from the dev CI widths, so a true zero difference can pass at 300 blocks).
Pooled = 0.5 x mean of the 3 original tables + 0.5 x mean of the 6 league tables.
1. **E1-B + fix is confirmed as the provisional Level 1 reference** if its pooled gain over E1-A has lower 95% bound
   > 0 AND on every one of the 9 tables (each league profile separately) the lower 95% bound of (E1-B+HU - E1-A) is
   above -M.
2. **E1-C replaces it** only if pooled (E1-C - E1-B+HU) has lower bound > 0 and point estimate >= 0.02 (meaningful),
   AND on every table the lower bound of (E1-C - E1-B+HU) is above -M.
3. If step 1 fails, E1-C becomes the reference only if it meets step 1's conditions itself; otherwise E1-A stays.
4. Tables where E1-C is Holm-significantly better / worse than E1-B+HU are listed as evidence for (or against) ICM0
   as a conditional tournament layer, whatever the decision.
Reported for every comparison and table: payout and chip EV (all-in-adjusted bb per SNG) with 95% CIs; position,
stack-depth and stage breakdowns (descriptive). No retuning; ICM0 diagnostics come after, on dev seeds.
