# W1: where L1.1 gains and loses tournament value (dev seed 381, exploratory)

Weakness programme, step 1 (user, 25 December 2026): find the largest recurring sources of lost tournament value
across whole hands and tournaments before choosing any new strategy work. Diagnostic only: L1.1 stays frozen and
nothing here is a candidate.

## Setup

- Slot 0 = L1.1 (`e1b_hu_sc`), or T1-icm (`sngnet:training/checkpoints/sng_t1_icm.npz`) on the same deals as a
  reference for what is achievable. T1-icm beat L1.1 head to head in instrument B (9921) but had never been
  played in the Level 1 fields.
- Fields: the nine frozen Level 1 fields plus a tenth, five T1-icm copies (`t1`). Standard SNG, 50 blocks x 6
  rotations per field and arm, dev seed 381 (seed 380 was a timing test). Code: `research/w1_play.py`.
- Every hand gets slot 0's **luck-removed value**: the change in its tournament equity (ICM, or the payout when
  the tournament ends) minus the all-in, board-card and hole-card corrections of `research/aivat.py`. A
  tournament's hand values add up to its board+deal AIVAT payout estimate, so any split of the hands adds up to
  the result. `research/w1_attr.py` (score, report), `research/w1_lines.py` (post-flop lines).
- Context cells (stage, players left, position, own and effective depth) are fixed before the cards are dealt,
  so each cell's sum is unbiased. **Line cells** (what was done in the hand) are accounting only: the line
  depends on the cards. Read lines by comparing the two arms on the same deals, not by their sign.
- Units: buy-ins per SNG (prize pool 6). Intervals: normal 95% over the 50 blocks; pooled = the Level 1
  pooling (0.5 x original fields + 0.5 x league).

## 1. Totals: L1.1 wins in every Level 1 field; its losses are against strong players

| Field | L1.1 | T1-icm | T1-icm minus L1.1 |
|---|---|---|---|
| soft | +0.85 | +0.82 | -0.03 [-0.15, +0.09] |
| competent | +0.17 | +0.57 | **+0.40 [+0.29, +0.51]** |
| deceptive | +0.81 | +0.67 | -0.14 [-0.26, -0.03] |
| weak station | +0.85 | +0.67 | -0.19 [-0.33, -0.05] |
| weak passive | +0.64 | +0.34 | -0.29 [-0.46, -0.12] |
| weak LAG | +0.78 | +0.87 | +0.09 [-0.03, +0.21] |
| weak fit-fold | +0.51 | +0.06 | **-0.45 [-0.59, -0.31]** |
| weak beginner | +0.90 | +0.81 | -0.09 [-0.19, +0.02] |
| weak mixed | +0.61 | +0.48 | -0.13 [-0.25, -0.01] |
| **pooled Level 1** | **+0.66** | **+0.61** | **-0.05 [-0.09, -0.01]** |
| five T1-icm (`t1`) | **-0.47** | +0.06 (mirror) | **+0.54 [+0.42, +0.65]** |

Measured against zero, the Level 1 fields show almost no "lost value": L1.1 beats all of them. The real gaps
show up against competent opponents: the `competent` field (+0.40 for T1-icm) and the T1 table (L1.1 -0.47).
T1-icm in turn gives a lot back against passive and fit-fold players (it under-exploits them). Neither agent
dominates. That is already a W4-relevant fact: the best achievable agent is not either of them.

## 2. The largest recurring loss: responding to post-flop aggression

Hands in which slot 0 faced a post-flop bet or raise and acted after it (about 4-9 per SNG for both arms, a
similar frequency):

| Field | L1.1 | T1-icm | T1-icm minus L1.1 |
|---|---|---|---|
| soft | -0.09 | -0.03 | +0.06 [-0.02, +0.14] |
| competent | -0.33 | -0.02 | +0.31 [+0.23, +0.39] |
| deceptive | -0.27 | -0.10 | +0.17 [+0.09, +0.25] |
| weak station | -0.15 | -0.05 | +0.10 [+0.03, +0.17] |
| weak passive | -0.21 | -0.15 | +0.06 [-0.02, +0.14] |
| weak LAG | +0.01 | +0.07 | +0.06 [-0.03, +0.14] |
| weak fit-fold | -0.39 | -0.25 | +0.14 [+0.07, +0.21] |
| weak beginner | -0.06 | -0.04 | +0.02 [-0.06, +0.11] |
| weak mixed | -0.23 | -0.10 | +0.14 [+0.06, +0.21] |
| **pooled** | **-0.200** | **-0.068** | **+0.132 [+0.101, +0.163]** |
| t1 | -0.33 | -0.13 | +0.20 [+0.14, +0.26] |

T1-icm does better in this situation in all ten fields (in seven of them the interval is above zero). It
is the only large item that goes the same way everywhere. Pooled, it is worth +0.13 buy-ins per SNG. That is several times
the largest candidate gain tested so far (P1 confirmed +0.019) and about 20% of what L1.1 wins in total.
Where it sits (pooled, T1-icm minus L1.1):

- calling two or more post-flop bets in one hand: L1.1 -0.122 vs -0.031, difference **+0.092 [+0.069, +0.114]**;
  L1.1 does this about twice as often (0.5-1.0 vs 0.2-0.6 hands per SNG)
- betting and then calling a raise: L1.1 -0.086 vs -0.028, difference **+0.058 [+0.041, +0.074]**
- T1-icm pays back part of this by folding to raises after betting more often: difference -0.040 [-0.046, -0.034]
- leading into the pre-flop raiser as the caller: +0.020 [+0.006, +0.034] (small)

In the strong fields this shows up as the **big blind defence**. "BB calls a raise" costs L1.1 -0.15 (competent),
-0.09 (deceptive) and -0.18 (t1) buy-ins per SNG, against -0.03 / +0.01 / -0.04 for T1-icm at a similar call
frequency. Almost all of the difference is in showdowns L1.1 loses after it has led the flop and called a
raise, or called bets on two streets.

This is the same mechanism found three times before, each time on one decision type: P7 (the all-in equity
gap is opponent-model error), PUB (L1.1 calls where the oracle folds, on the turn and river), and Slumbot
(the range is not narrowed enough after the opponent calls or bets). W1 shows that it is not one decision. It is
the bot's whole response to aggression after the flop, in every field, and it is the largest recurring item.

## 3. Where L1.1 is ahead of T1-icm

- Hands with no flop, pooled: about -0.14 for T1-icm (pooled total -0.05 = flop hands +0.09 + no-flop
  -0.14). T1-icm's shove-heavy pre-flop play does badly against passive and fit-fold tables, and its
  heads-up stage is worse (players left = 2: -0.065 [-0.080, -0.050] pooled; `<10 bb` effective: -0.060).
- In the strong fields the pre-flop picture reverses: against `t1` and `competent`, T1-icm wins far more
  uncontested pots (+0.27 per SNG in both, mostly shoves and opens that everyone folds to). L1.1's 2.5x
  opens lose -0.24 per SNG at the T1 table, because they get re-shoved (as found in the B attribution).

## What this means for the programme

1. **W3 first** (already started on the same deals, 381): play L1.1 with T1-icm's policy swapped in at one
   node only (post-flop facing a bet; all post-flop; all pre-flop) over whole tournaments. This tests whether
   the accounting gap is causal and how much an implementable policy recovers, including any interaction with
   the rest of L1.1's play.
2. Then an **information oracle** for the same node: L1.1's own decision rule, but with equity computed
   against the opponents' true cards. It separates "wrong beliefs" from "wrong response to the right
   belief".
3. **W2 exploiters** target this weakness first: an attacker that barrels (bets two or three streets with
   polarised ranges) and raises L1.1's leads, alongside the pre-flop re-shove attacker that T1-icm already is.

Caveats: one dev seed, 50 blocks. Line cells are accounting and not causal. T1-icm is one reference agent
(greedy, trained on its own trajectories), not an optimum.
