# E1-B attack test: can low-showdown bluffers exploit the confidence-aware call threshold?

Frozen 2026-12-21 before seeds 498/499 were used. E1-B = `e1b:conf,0.4` (PR 17), unchanged;
E1-A frozen control. Question (user, 09:44Z): low showdown frequency is not low bluff frequency;
does E1-B's read get exploited when the two are decoupled?

## Opponent profiles (`poker/agents/profiles.py`, frozen)
| Profile | spec | showdown (E1-B's wtsd estimate, monitor 4520) | bluff share of bets | role |
|---|---|---|---|---|
| value bettor | `profile:value` | 0.29 | 0.00 | intended target |
| frequent bluffer | `profile:bluffer` | 0.28 | 0.42 | primary attack |
| aggressive balanced | `profile:aggbal` | 0.42 | 0.30 | realistic challenge |
| calling station | `profile:station` | 0.87 | 0.00 | protection check |
| adaptive switcher | `profile:switch` | 0.28 | 0.18 | value 100 hands, then bluffer 100, repeating |

Value and bluffer have identical preflop ranges and value thresholds; the bluffer's call threshold was
set (0.62 -> 0.52) on monitor seed 4520 only to match the value bettor's showdown rate (0.18 -> 0.28).
No outcome was used to set any profile.

## Runs
1. `research/e1b_attack.py --seeds 498 499 --decks 400 --diag-decks 400`: per profile, E1-B and E1-A each
   in slot 0 vs five copies of the profile, same decks and seats, 300-hand sessions, all-in-adjusted
   bb/100, paired difference. Diagnostics: fold rate vs bluff-tagged and vs value bets (intent tag
   from the profile, never visible to agents), mean competence weight w by hand of session, share of
   extra margin applied before 10 showdown observations of the bettor.
2. `research/disagree.py --seeds 498 499 --decks 400 --chunk 50 --K 16 --tables p_value p_bluffer
   p_aggbal p_station p_switch --actor e1b:conf,0.4 --refs nodelta=nodelta`: every spot where E1-B's
   action differs from its own decision with the margin shift off (same beliefs, same RNG), scored by
   forced-action replay (E1-B continues). EV lost on wrong folds = sum of positive (call - fold) per 100
   E1-B hands; EV saved on right folds = sum of negative.

## Decision rule
Per profile, pooled over the two seeds; Holm over the 5 profiles (two-sided 0.05).
- **E1-B SURVIVES** if no profile shows a Holm-significant loss (E1-B < E1-A) and the bluffer's lower
  95% bound > -25 bb/100.
- **E1-B EXPLOITED** if the bluffer shows a Holm-significant loss.
- Otherwise NOT DEMONSTRATED.
The value-vs-bluffer contrast (difference of the two paired effects) is reported with its CI.
Diagnostics are descriptive. No change to E1-B or the profiles after seeing 498/499.
Chip EV in 100 bb cash only; SNG not measured. Five copies of one profile is a deliberately extreme table.
