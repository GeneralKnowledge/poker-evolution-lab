# T1-icm short-stack shove attribution, stage 1 (cheap diagnostic, 2026-12-26)

Thread "Rebuild the poker bot around T1-icm", following the external review's request to attribute T1-icm's
3-6-handed shoving before building on it. Funnel stage 1: stored histories only, no new games, no seeds used.

Cost gate (declared before launch): cheap test = analytic shove-vs-fold valuation on stored B 9921 histories;
expected runtime 5-15 min on 1 CPU core (actual 4 min 22 s); scale to stage 2 only if the any-two shove is
common 3-6 handed AND it looks either clearly positive or clearly negative against stronger callers; stop if
the extraction does not reproduce B's action counts (it did: 1,375 T1 first-in shoves).

Data: `/mnt/project-files/poker-crossplay/b9921/9921_e1b_hu_sc__sngnet_..._sng_t1_icm_npz.jsonl.gz`
(T1-icm vs L1.1, 3v3, 360 SNGs). Code: `research/t1_shove_attr.py`. Rows: `results/t1shove/nodes.jsonl.gz`
(14,195 T1-icm first-in decisions with 3-6 players left), `results/t1shove/summary.json`.

Method: at every first-in decision the real state (stacks, blinds, antes, seat order, payouts, T1's hand class)
is valued in end-of-hand ICM buy-ins: shove minus fold, against models of the players behind (top X% callers;
L1.1's observed call rate in the same players-left x stack bucket; an ICM best-response caller that knows
T1's observed shove range in that bucket). At most one caller; class-level equities with exact card-removal
weights between the two hands. These are model valuations, not observed outcomes.

## 1. T1-icm does NOT shove any two 3-6 handed

Share of first-in decisions that are all in, hands in the bottom 50% (by equity vs a random hand):

| Players behind | <= 8 bb | 8-12 bb | 12-16 bb | 16-20 bb |
|---|---|---|---|---|
| 1 (small blind vs big blind) | 0.95 | 1.00 | 1.00 | 0.53 |
| 2 (button) | 0.21 | 0.12 | 0.17 | 0.12 |
| 3 | 0.03 | 0.02 | 0.00 | 0.00 |
| 4-5 | 0.00 | 0.00 | 0.00 | 0.00 |

With 3+ players behind it shoves mainly top-20% hands (54-95%). The "any two at <= 12 bb" behaviour (RP4)
is heads-up plus the small blind against the big blind alone; elsewhere T1 is a fairly tight shover.

## 2. Value of T1's actual shoves (50/30/20, buy-ins per decision, 1,262 shoves at <= 20 bb; SE ~0.0006-0.0009)

| Callers behind call with | all shoves | bottom-50% hands | top-20% hands |
|---|---|---|---|
| top 5% | +0.0075 | +0.0067 | +0.0087 |
| top 10% | +0.0010 | +0.0012 | +0.0026 |
| L1.1's observed rate | -0.0024 | -0.0119 | +0.0034 |
| top 20% | -0.0060 | -0.0085 | -0.0014 |
| ICM best response to T1's range | -0.0096 | -0.0202 | -0.0020 |

- Against L1.1's real calling, T1's first-in shoves are worth about zero in end-of-hand ICM (-0.003 per seat
  per SNG, at ~1.2 shoves per seat). They are not where T1-icm's +0.23 comes from. That agrees with the
  earlier attribution (`t1_attribution_9921.md`): the edge is L1.1 opening 2.5x and getting re-shoved, and
  "T1 shoved, all folded" pots in the accounting are blinds collected, not value over folding.
- A caller that knows how wide T1 shoves takes about 0.01 buy-ins per shove (-0.011 per seat per SNG); the weak
  hands (from the button or small blind) lose 0.02-0.03 each. So the any-two part is exploitable
  but small in money terms at this table.
- Payout structure flips the sign: the same shoves are +0.006 (best-response caller) to +0.010 (L1.1's rate)
  at 65/35/0 and +0.016 / +0.019 at winner-take-all. T1-icm is tuned for 50/30/20 by training, so this is a
  format dependency to keep in the attribution, not a defect.

## Caveats

End-of-hand ICM ignores future blind pressure and skill (V1 showed it can mislead both ways), so these are
directions, not payouts. One roster (3v3 vs L1.1), not the Level 1 fields where T1-icm is behind L1.1 (W1 dev
381: pooled -0.05, fit-fold -0.45, passive -0.29, station -0.19; T1's no-flop play is the part that loses there).
At most one caller is modelled.

## What would justify stage 2

A controlled whole-tournament check (about 30 min CPU, user go needed): T1-icm with its button/small-blind weak-hand
shoves replaced by the best-response-safe set, vs frozen T1-icm, on the Level 1 fields plus the T1 table. Worth
it only as part of the T1 attribution package in the roadmap, because the money at stake here is ~0.01/SNG,
far less than T1's -0.45 against fit-fold tables.
