# Trait observer audit (milestone 3, before v2), dev seed 86, exploratory

`research/trait_audit.py`, `results/trait_audit_86.json`. 10 archetype profiles x 20 blocks x 6 rotations = 120 SNGs
per profile (deep200; same table as v1: observer, archetype, its trait-free twin, 3 competent players). Each
agent wrapped in a scoring-only tap that logs its own cards, so the same games give a full-information signal
beside the v1 public signal. Every trait also counts its trigger situations (not only fires).

Found on the way: v1's Recorder did not pass `new_hand` on, so a wrapped agent kept seat 0. Harmless in v1 (only
the observer was wrapped); fixed for the audit's wrappers.

## One-session flag rates (true traits detected / flags on profiles without the trait)
| Signal source | vs whole population (v1) | vs own twin (oracle style baseline) |
|---|---|---|
| public (v1 signals) | 0.21 / 0.045 | 0.09 / 0.016 |
| full information (cards known) | 0.35 / 0.032 | 0.26 / 0.030 |

## Causes, in order of size
1. **Too little evidence per session (the ceiling).** Most traits meet 1-5 trigger situations per SNG and fire
   1-3 times: ace attachment 3.4 / 2.8, fit-or-fold 1.8-1.9 / 1.4-1.6, concealment 3.8-5.2 / 1.9-3.4, fear 2.6 / 1.9,
   tilt 3.8-4.8 / 1.5-2.1, good fold 2.6 / 1.0. Sunk cost (0.2-0.3 triggers, 0.1-0.2 fires) and chase (0.9 / 0.6)
   almost never happen. Only overconfidence gets real evidence (28 triggers, 14 fires) and it is the only
   trait detected in half the sessions. Even with every card visible, one-session detection is 0.26-0.35. No
   observer can recover these traits from one SNG; evidence has to accumulate across sessions.
2. **Showdown-only visibility.** Cards are known only at showdown, which halves what is seen: concealment
   (trapper) 0.88 with cards vs 0.39 public; ace attachment (ace believer) 0.69 vs 0.25.
3. **Public signals that measure the wrong thing (overlap).** The public sunk-cost signal (shown high card that
   called a turn / river bet) flags the OVERCONFIDENT profile (0.30) more often than the sunk-cost profiles
   (0.13-0.18); the true sunk-cost situation occurs 0.2 times a session, the public proxy 5-6 times. Public
   concealment flags the frightened player 0.18 (fear also produces checks). Public chase is 0.12 on its
   profile vs 0.09 on the trapper.
4. **Style read as trait.** Comparing with the twin cuts false flags (0.045 -> 0.016 public) but also halves
   detection, because the twin's own sample is just as small. A style-conditioned baseline needs a fitted
   model of the population, not a second small sample.
5. **Multiple tests.** Nine z >= 2 tests per player per session: ~0.2 false flags per player by chance alone
   (observed 0.4). Flags with no prior on how common a trait is overstate.

## What this means for v2
- Judge recovery over accumulated hands (several sessions per player), not one SNG; one-session numbers are
  bounded by the evidence ceiling above and should be reported as a separate, lower bar.
- Replace z flags with per-trait posteriors (strength, with uncertainty) from a likelihood model of public
  events given style and trait, fitted on training players with known truth; folded hands' betting counts as
  evidence, showdown cards enter with the showdown selection modelled.
- Drop or redesign proxies that measure other traits (sunk cost, chase); generate profiles with random
  overlapping trait mixes so "overlapping" is tested, not four hand-picked combinations.
- Baselines a v2 must beat: v1 flags, style only (traits guessed from observed style), and prevalence prior.
