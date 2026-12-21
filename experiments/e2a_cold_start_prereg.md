# E2-A cold start in six-entrant Sit & Gos (pre-registration)

Frozen 2026-12-21 before confirm seed 479 was used (the last unused seed of the 450-499 range).
Track E2 (user, 2026-12-21 09:48Z): the bot plays, the human supervises; E1-A and E1-B stay frozen.
Every agent is created fresh for every tournament, so each tournament is a cold start.

## Arms (slot 0; identical seeds, seats, cards)
- static: E1-A with opponent adaptation off (`mathematical_frozen`)
- E1-A: frozen incumbent (`mathematical`)
- E1-B: `e1b:conf,0.4` (PR 17, cash-tuned)
- cold: `cold:0.4,asym` (`poker/agents/coldstart.py` v2): table-level shrinkage of opponent estimates,
  belief-change log, and a fold-more-only call shift when a bettor rarely bets when checked to
  (no shift for unknown players).

Exploratory history (dev seed 39, results/e2a_explore_39.json + ablation in the report): cold v1
(symmetric shift: also call more against frequent bettors) lost -0.153 payout vs E1-A at the deceptive
field; v1 with the shift off was +0.001, so the "call more" half caused it. v2 = fold-more only:
deceptive +0.018, competent -0.024, soft -0.012 (all n.s.). One revision; frozen now.

## Fields
soft (random, station, tight, aggressive, balanced); competent (five styles); deceptive (value bettor,
bluffer, switcher, baitswitch, showbluffer).

## Data and rule
`research/e2a_cold_start.py --seed 479 --blocks 300 --confirm` (300 tournaments x 6 seat rotations per
field and arm, standard config: 1500 chips, 50/30/20).
Primary metric: payout return (tournament utility), paired per block.
Comparisons (12, Holm at 0.05 two-sided): per field, E1-A - static (does adaptation help from a cold
start?), E1-B - E1-A, cold - E1-A, cold - E1-B. Labels: Holm-significant -> "X better", else
"no established difference". Learning curves (slot-0 all-in-adjusted bb/100 by hand window 0-20,
20-50, 50-100, 100+) are descriptive only. No change after seeing seed 479.
