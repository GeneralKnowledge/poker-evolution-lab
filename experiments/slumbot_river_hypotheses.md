# Slumbot large-pot river losses: hypotheses FROZEN before the held-out check (2026-12-24)

Developed on seed 423 hands 0-9999 only (`results/external/slumbot/river_dev.json`, `research/external/river_diag.py`).
Held-out: seed 423 hands 10000-19999 and the seed 420 pilot (1,700 hands), not looked at by section until this file is
committed. Code and thresholds below are frozen with this commit; the held-out run uses them unchanged.
Qualifying hand = river showdown where at least 50 bb changed hands. Read-only: L1.1 unchanged.

Dev facts behind each hypothesis (bb/100 of all dev hands unless stated):
- Replay reproduces all 49,061 live decisions (seed 423) and 4,207 (seed 420).
- A: losing qualifying hands: 88% of L1.1's chips went in through its OWN bets/raises (river value bets 52%, turn value
  bets 20%, flop value bets 7%, river/turn value raises 7%); calls 9% (mostly all-in calls after its own value raise).
- B: river value bets, stated equity 0.74 (BB) / 0.77 (BTN) vs actual equity against Slumbot's real hand when it
  continues 0.40 +/- 0.08 / 0.46 +/- 0.09; turn 0.70/0.74 vs 0.44/0.50; flop 0.67/0.70 vs 0.50/0.54. Bets are pot size.
- C: river calls facing a bet: 20 in 10,000 hands, +8.4 bb/100 (not a loss).
- D: Slumbot's hand inside L1.1's assumed range (PIT, 0.5 = calibrated): 0.42 on the river with no earlier call,
  0.55 after one call of our bets, 0.67 after two or more (49% in the top quarter).
- E: L1.1's 150-sample equity vs 4,000 samples on the same assumed range: mean error +0.003 +/- 0.004, mean |error| 0.03.
- F: big blind folds 2.8% to an open, calls 85%, 3-bets 12%.

| id | hypothesis (mechanism) | held-out pass rule |
|---|---|---|
| H1 | Pot building, not calling: the loss comes from L1.1's own bets/raises | in losing qualifying hands, own bets/raises >= 70% of L1.1's chips and calls <= 20% |
| H2 | Decision rule: L1.1 value-bets when equity vs its WHOLE assumed range >= 0.5, but only hands that beat it continue | river value bets pooled over seats: actual equity when Slumbot continues has upper 95% bound < 0.5, AND stated minus actual >= 0.20 |
| H3 | Range estimation: L1.1 under-narrows Slumbot's range after Slumbot calls its bets | river PIT after 2+ calls >= 0.60 AND exceeds the no-call PIT by >= 0.15 |
| H4 | NOT an equity-calculation failure | |mean MC error| < 0.01 and mean |error| < 0.05 |
| H5 | NOT a river-calling failure | river calls facing a bet contribute > -5 bb/100 |
| H6 | Position: the big blind's very wide defence feeds the large pots | big-blind fold-to-open < 5% AND big-blind large-pot loss more negative than the button's (per 100 hands of all hands) |

Classification asked by the user (range / equity / threshold / earlier commitment): H4 tests equity, H3 range, H2 the
decision threshold (applied to the wrong quantity), H1 + the money map earlier commitment.
