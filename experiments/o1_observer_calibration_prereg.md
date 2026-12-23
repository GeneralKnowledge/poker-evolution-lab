# O1 (read-only): L1.1's opponent ranges vs the fixed-mixture range observer — pre-registration

Status: written 22 Dec, FROZEN at the commit that adds this file, before the confirmation run.
Candidate id **O1-read**. User go 22 Dec 13:10 ("Start with the opponent-model experiment ... a read-only comparison
of the current ranges against the fixed-mixture range observer ... calibration against actual holdings, particularly
by street, price, number of opponents and aggressor type ... don't apply a global range-narrowing multiplier").

This is a test of the **fixed-mixture** range observer (tempers at their prior weights). It is not a test of
"self-checking": the range v3 ablation found per-player trust adds nothing, so the adaptive weights (arm A) are
reported for reference only and gated on nothing.

## What is frozen
- Parent: L1.1 (`e1b_hu_sc`, `poker.reference.CURRENT`), unchanged; its `code_sha256` is recorded in the output.
- Observer: `poker/reads/selfcheck.py` as frozen at 700a53a, tables `results/range_v2_tables.json`
  (sha256 744880c9...cdfd6), forget 0.995, prior 0.4 / 0.3 / 0.2 / 0.1, tempers 1 / .5 / .25 / 0.
- Measurement: `selfplay/investigate/rangecal.py` at this commit. Nothing uses the observer in a decision; every
  run checks the history digest of one rotation per block against a plain run (must be 0 mismatches).
- Sampling of decisions: slot-0 L1.1 decisions facing a bet with recorded ranges; every facing-all-in decision,
  40% of other pre-flop, 15% of other post-flop. Equity 1,000 draws (bL, bF, bA); truth exact / 4,000 runouts.

## Dev check (seed 302, 10 blocks per population; plumbing only, not evidence)
Run to check the code; nothing was tuned (there is nothing to tune). Pooled over five populations (n = 3,281):
holding log loss F − L −1.5 nats; 80% sets cover 0.92 (F) vs 0.60 (L); mean |b − c| 0.109 (F) vs 0.115 (L);
facing all-in (n = 681) bias +0.094 (F) vs +0.098 (L). The gate script, dry-run on these dev outputs, gives G1 and G2 pass, G3 and G4 fail
(harm: flop bets, `arch:ace_believer`). Expectation: the confirmation may well repeat that; the gates were not
changed to avoid it.

## Confirmation run
Seed **9940** (confirmation set; reserved with the poker lab thread). 40 blocks x 6 rotations = 240 SNGs per
population, slot 0 = L1.1:

    python -m selfplay rangecal POP --seed 9940 --blocks 40 --confirm --out results/p7/o1/POP_9940.json

Gated populations (evaluation): `mixed_competent`, `competent_lunatic`, `overlapping`, `changing`.
Reported, not gated: `mirror` (diagnostic). Seed 9941 is held back unused, for a rerun only if a run fails for a
technical reason (not for a disappointing result).

## Gates (95% bootstrap over tournaments, pooled over the four gated populations unless stated)
- **G1 holdings.** Mean log loss of the actual holding, F − L: upper bound < 0, pooled AND in each of the four
  populations.
- **G2 equity, all decisions.** Mean |b − c|, F − L: upper bound < 0.
- **G3 equity, facing all-in** (the P7 finding). Mean |b − c| on facing-all-in decisions, F − L: upper bound < 0.
- **G4 no harm.** In every stratum with n >= 100 of: street x (all-in / bet), price bucket, number of opponents,
  aggressor type: NOT (F − L mean |b − c| > +0.01 with lower bound > 0).

Verdict, applied mechanically by `python -m selfplay rangecal-decide POP=path ... --out results/p7/o1/decide_9940.json`
(`rangecal.decide`, committed with this file; dry-run on the dev outputs only to check that it runs):
- G1-G4 pass: the fixed-mixture observer is a **credible input** for a separate decision candidate (O2), which would
  need its own pre-registration and frozen evaluation against L1.1 on fresh seeds.
- G1 passes, G3 fails: the observer reads holdings better but **does not fix the all-in gap**; the all-in /
  late-street range problem needs its own model work before any decision candidate.
- G1 fails: no evidence the observer is a better opponent model at L1.1's decision points.
- Any other combination is reported gate by gate, without a summary label.

Also reported (not gated): bias b − c, calibration bins and binned calibration error for L, F and A; 80% set
coverage; strata by hands seen of the aggressor and by whether the aggressor's type was in the observer's training
population.

## What this does not establish
Read-only. Whatever the verdict, it says nothing about tournament returns: better calibrated equity does not by
itself mean better decisions under ICM. Chips are not involved.
