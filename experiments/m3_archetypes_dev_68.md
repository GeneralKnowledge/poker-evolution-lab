# Archetype discovery, first run (dev 68, deep200, 10 blocks x 6 rotations = 60 sessions per profile)

Exploratory baseline for the Behavioural Archetypes requirement (R-D). Observer = public-play trait signals
(research/m3_archetype_discovery.py), flag at z >= 2 against the untraited population.

- Pooled over 60 sessions (10 unshifted profiles): 10 true flags, 15 false flags, 4 missed (precision 0.40,
  recall 0.71). Found: ace attachment and fit-or-fold (ace believer), concealment (wild slow-player, trapper),
  fear, tilt, overconfidence, fit-or-fold (nit), sunk cost (gambler). Missed: chase, good fold, and the mixed
  human's ace attachment and sunk cost.
- Within ONE session (what matters at a table): best traits are flagged in only 16-50% of sessions
  (overconfidence 0.48, trapper concealment 0.50, fit-or-fold 0.38, tilt 0.17, fear 0.16). Traits fire rarely:
  1-4 deviations per session for most profiles (11-15 for the wild slow-player and overconfident), so one SNG
  holds little evidence.
- False flags are mostly STYLE read as TRAIT: tight base styles fold more on the flop (fit-or-fold) and the
  "sunk cost" signal (shown high-card hands that called turn / river bets) fires on trait-free twins 10-22% of
  sessions. The twin control is doing its job: it shows these two signals are not yet trait-specific.
- Mid-session shift (at the player's 60th hand; ~36 of 60 sessions reach it): after ace believer -> tilter the
  tilt signal appears and ace attachment disappears; after trapper -> frightened, fear appears and concealment
  disappears. Fit-or-fold persists across the ace believer's shift (the tilter's tight base style).

Next for this line (not started): style-conditioned baselines (compare a player with players of the same
observed style, not the whole population), signals that use the betting history of folded hands, and Bayesian
trait posteriors with confidence instead of z flags; then use the reads in a decision candidate (M4).
