# Slumbot large-pot river losses: result (2026-12-24)

Hypotheses frozen in `experiments/slumbot_river_hypotheses.md` (f546785) on seed 423 hands 0-9999, then checked unchanged on
held-out data (seed 423 hands 10000-19999 + seed 420 pilot, 11,700 hands). Read-only: L1.1 unchanged. The replay
reproduces every live decision (49,061 + 4,207), so the equities, ranges and reasons below are what L1.1 actually used.
Files: `results/external/slumbot/river_{dev,holdout}.json`, `river_{dev,holdout}_check.json`.

| id | mechanism | dev | held-out | verdict |
|---|---|---|---|---|
| H1 | the loss is pot building, not calling | own bets/raises 88% of chips lost, calls 9% | 81% / 16% | **PASS** |
| H2 | value-bet rule: bets when equity vs its WHOLE assumed range >= 0.5, but only better hands continue | river: stated 0.76, actual when Slumbot continues 0.42 +/- 0.06 | stated 0.76, actual 0.47 +/- 0.05 (upper bound 0.52) | **FAIL on the pre-set rule** (gap 0.30 holds; "loses when called" not shown pooled) |
| H3 | range: under-narrows Slumbot after it calls | river PIT 0.42 -> 0.68 after 2+ calls | 0.45 -> 0.67 | **PASS** |
| H4 | not an equity-calculation error | MC error +0.002 +/- 0.004 | +0.004 +/- 0.003 | **PASS** |
| H5 | not a river-calling error | river calls +8.4 bb/100 (20) | +5.5 (39) | **PASS** |
| H6 | big blind's wide defence feeds the large pots | folds 2.8% to opens; large pots BB -29.9 vs BTN -18.9 | 2.6%; BB -27.9 vs BTN -4.1 | **PASS** |

## What it means (in the user's four categories)

- **Equity calculation: no.** The Monte Carlo is unbiased and precise enough (mean |error| 0.03).
- **River calling / decision threshold on calls: no.** River calls facing a bet are rare (59 in 21,700 hands) and win money.
- **Earlier commitment by its own betting: yes, the main route.** In losing large pots ~85% of L1.1's chips go in
  through its own pot-size "value bets" (river ~50%, turn ~20%, flop ~7%) and value raises; flop-turn-river pot-size
  bets reach 200 bb by the river.
- **Range estimation: yes.** After Slumbot has called two of L1.1's bets, Slumbot's real hand sits at the 67th
  percentile of the range L1.1 assumes (49% in its top quarter): each call narrows the assumed range only to 87.5% of
  hands (keep 0.75, halved by `narrow` 0.5).
- **Decision rule: partly.** L1.1 compares equity against the whole assumed range with 0.5, not against the hands that
  would call a pot-size bet. Stated equity overshoots the actual equity of continuing hands by 0.30-0.34 on every street,
  in both halves. Whether river value bets lose money once called is clear for the big blind only (below).

## Position (post-hoc, not a frozen hypothesis)

River value bets when Slumbot continues, actual equity: **big blind 0.40 +/- 0.08 (dev) and 0.40 +/- 0.07 (held-out)**;
button 0.46 +/- 0.09 and 0.57 +/- 0.08. The big blind acts first after the flop and leads pot-size "value bets" into
Slumbot, which continues only with better; on the button the same bets roughly hold up. The big blind also defends
97% of hands against an open. Needs its own frozen check before it is treated as established.

## Not done

No candidate fix and no L1.1 change. A fix would be a separate candidate with its own prereg (e.g. value threshold vs
the calling range, narrowing after calls, big-blind leading); each is a different mechanism and should be tested alone.
