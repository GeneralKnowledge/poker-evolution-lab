# Alien track, dev round 1: fingerprints, open-set programs, phase transitions

**Status: exploratory (dev).** Discovery data only, nothing pre-registered, nothing confirmed, no agent changed.
Charter and register: `experiments/alien_track.md`.

Data: the reference arm of the O2 confirmation run (`/mnt/project-files/poker-p7/o2-9942/<pop>/reference`,
seed 9942, 8 populations x 480 tournaments, every decision of every seat with all hole cards). O2 used these
records for its own test; here they are discovery data. 1.50M decisions. L1.1's own seats are left out: we model
opponents. Tournaments split by fixed hash into fit (60%) and check (40%); all numbers below are on check
tournaments, 95% intervals over tournament blocks. Behaviour is coded as tokens (fold, check, call, small
aggression, large aggression, all-in aggression) in observable contexts (street, facing a bet, depth band,
heads-up or multiway, stage); no hand categories go in.

Runtime: under 2 minutes each on 4 CPU cores.

## AX1 Behavioural fingerprints (H-FP), `research/alien/fingerprints.py`

A session is one opponent seat in one tournament (13.5K sessions). The method sees only token counts per
context, learns K "decision rules" by EM with no labels, reads the first half of a session's hands, and predicts
the second half. Mean log loss per decision vs one pooled rule for everyone (gain, nats per decision, higher is
better):

| Read of the opponent | Learn early, predict late | Shuffled halves (control) |
|---|---|---|
| Own frequencies (conventional HUD-style counts) | +0.0004 [+0.0002, +0.0005] | +0.0003 |
| Unsupervised groups, K = 3 (best K) | +0.0041 [+0.0020, +0.0057] | +0.0069 |
| Unsupervised groups, K = 8 | +0.0004 [-0.0021, +0.0024] | +0.0021 |
| Bank of the 26 true programs, identity inferred | +0.0067 [+0.0050, +0.0082] | +0.0087 |
| Label oracle (true program known) | +0.0236 [+0.0197, +0.0274] | +0.0182 |

1. **Unlabelled groups carry real but small information.** K = 3 gets 17% of the oracle's value (38% with
   shuffled halves); finer groupings overfit and lose it. The three groups are roughly "default/tight",
   "large aggression" (overbettor, persona:B/D, style:aggressive, overconfident) and "ICM shover" (icm0, the
   tilt spiral after its switch). Agreement with true programs is low (NMI 0.13).
2. **Known-answer check is too weak to pass or fail.** The same-program pairs (persona:A / style:tight,
   persona:B / style:aggressive) land together, but most programs also land together (median pair JS 0.08), so
   this says little at K = 3.
3. **New, H-N1: identity is phase-local.** Every read keeps more of its value when early and late hands are
   mixed than when early hands must predict late ones (K = 3: 38% vs 17% of the oracle). Behaviour changes over
   a tournament in ways stage and depth bands don't absorb.
4. **New, H-N2: inferring which program someone runs beats counting what they do,** 17x here (+0.0067 vs
   +0.0004) at about 70 decisions per half. Counts barely move off the prior in that sample; a program bank
   pools evidence across contexts. This is closed-world: see AX1b.
5. Specs whose early play misleads (bank gain below zero): scn:switcher3 (its fixed twin is positive),
   arch:mixed_human, impulsive_gambler, persona:C, style:adaptive, style:positional. That is a plausible
   "changes during the tournament" list, but it is not a test.

## AX1b Open-set check (H-C / H-N2), `research/alien/bank_open_set.py`

Each opponent is read with a bank that leaves out its own program, as with an opponent nobody has seen.

| Bank | Gain vs pooled |
|---|---|
| Closed (own program in the bank) | +0.0067 [+0.0050, +0.0082] |
| Open (own program left out) | **-0.0043 [-0.0055, -0.0032]** |
| Open + "none of the above" explanation (pooled rule, prior 1/2) | +0.0003 [-0.0004, +0.0008] |

The bank still helps for 17 of 26 programs when their own is missing, but it commits confidently to the wrong
program for the unusual ones (icm0 -0.073, mixed_human -0.018) and that dominates. Keeping an explicit
"none of the above" explanation removes the harm and also removes the gain. **This repeats a known result:**
PR 19 (E2-B) found identification over-confident on unfamiliar opponents (> 0.9). It is recorded here so the
alien track does not rediscover it again, and because it gives H-C its sharpest test: competing explanations
only help if the set includes one that admits ignorance, and the cost of that admission is currently all of the
gain.

## AX2 Behavioural phase transitions (H-B), `research/alien/phases.py`

Per opponent program and driver (own stack, hand number, last hand's result), the outcome "aggressive" with an
offset for the program's own rate in each context. Smooth (cubic) vs one-step vs two-step change, in
milli-nats per decision on check tournaments.

| Check | Result |
|---|---|
| **"Behaviour changes after a loss"** (last hand's result): a strong two-step effect in *every* program, cuts at -0.6 and -0.1 bb, step beats smooth by 2-7 mnats, *including all fixed twins that never tilt* | **Artefact, caught.** With seat position in the offset it vanishes everywhere. The button moves one seat per hand, so last hand's blind loss tells you this hand's seat. A tempting false discovery that the fixed twins flagged |
| scn:switcher3 (logged switch) vs its fixed twin, driver hand number | Switcher: step at hand 36, +2.4 [+1.4, +3.4], two-step beats smooth by +1.3 [+0.1, +2.4]. Twin: nothing (+0.1 [-0.1, +0.3]). **Known answer passes** |
| persona:F (truth: modes at 15 and 40 bb), depth band removed from the offset | Step found at 44 bb (+5.2 [+3.5, +6.8]). The 15 bb switch is missed (second cut at 5 bb), and a smooth curve does as well (-1.1 [-2.2, +0.1]). **Half passes** |
| icm0, stack driver | Strong but smooth (+7.7; steps 4 mnats worse): ICM play changes gradually with depth, not in regimes |
| Stack cuts near 70 bb in many programs, including twins | Not a regime: 70-75 bb is the starting stack, so the cut separates "won early" from "lost early" and the tournament phase |

So far, H-B holds where it was built in (a logged switch, a 40 bb mode) and nowhere else in this population.
Pooling sessions blurs switches that happen at different times; a per-session change-point read is the next
step, and change detection is already known to be slow (PR 6 C3, ledger: change detection v2).

## What goes to the main lab

Nothing to implement yet. Two notes for their opponent work:
- Seat position must be in any "reaction to the last hand" feature, or the model learns the button rotation.
- A program-bank read uses short samples far better than frequency counts on familiar opponents, but only
  with an explicit "unfamiliar" explanation is it safe on new ones, and then it gains nothing yet.

## Next (dev, small, on seeds 340-359 or existing records)

1. Make the "none of the above" explanation earn its keep: tempered posteriors and a novelty test that decides
   when to trust the bank (H-C), scored per familiar and unfamiliar opponent.
2. Phase-indexed fingerprints (H-N1): a read that expects an opponent's rule to move with the tournament phase.
3. AX3 behaviour as a language (H-A) through HIIT's reader interface once it lands, so the score is a
   decision-time read (`next_action`, `strength`) next to L1.1's own.
