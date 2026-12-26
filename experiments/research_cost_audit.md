# Research cost audit: this thread's expensive runs (W1-W4, 25-26 Dec), and the cost gate

Rule (user, 26 Dec 11:16Z): a four-stage funnel (cheap diagnostic, then controlled, then development, then
confirmation). Each stage needs the previous one to justify it. Every run declares its cheap test, runtime, scaling
condition and stop rules first. Gate: `research/expgate.py`, template `experiments/gate/TEMPLATE.json`; `w1_play.py`
now refuses runs over 10 blocks or on confirmation seeds without a passing plan.

## Where the time went (wall clock, 4 cores; from run logs and file times)

| Run | Wall time | Generating games | Evaluating beliefs inside play | AIVAT scoring |
|---|---|---|---|---|
| W1 L1.1 + T1, 381 (10 fields x 50 blocks) | ~4 min + scoring | ~all | 0 | ~10 min |
| W3 swaps, 381 (3 nodes) | ~7 min | ~all | 0 | shared |
| Bundle 382 (L1.1, T1, swap, info) + W2 | ~12 min + 41 min W2 | ~all | 0 | ~10 min |
| W4 fair, 382 | 64 min (competent 27) | ~3 min | ~60 min | ~6 min |
| Replication 9970 (4 arms) | 111 min | 10 min (3 plain arms) | 77 min (fair) | 24 min |
| Population 9970 | 182 min (competent 112) | ~1 min | ~180 min | 6 min |
| Fix reruns 9970 (fair2, pop2, 3 fields) | 94 min | ~0 | ~94 min | ~10 min |
| Bank 9970 | 291 min | ~1 min | ~290 min | ~10 min |
| **Total** | **~14.5 h** | **~0.5 h** | **~12 h (83%)** | **~1.3 h** |

Plain policies cost ~20 s per field and arm (300 SNGs). Nearly all of the cost is the oracles recomputing
likelihoods by program replay at every decision of every tournament, in every arm separately.

## Could a cheaper design have answered it? (per-block SDs from the runs themselves)

`blocks for sign` = blocks needed for the 95% interval to exclude 0 at the effect found; `pilot 10` = what
`expgate.py size` says from the first 10 blocks alone (conservative SD, 80% power for 0.05).

| Question | Blocks run | Effect, SD/block | Blocks for sign | Cheapest first test that would have answered or falsified it |
|---|---|---|---|---|
| T1-icm vs L1.1 by node (W1) | 50 | -0.05, 0.16 | 39 | Needed: cheap anyway (4 min) |
| Swap vs L1.1 (W3, 382) | 50 | +0.093, 0.14 | 9 | 10-block pilot gives sign; 50 for size was fair |
| Info oracle (382) | 50 | +0.51, 0.16 | 1 | 2-5 blocks, or one-step counterfactual values on saved L1.1 states |
| Exploiters, 383 then 384 | 40 then 200 | +-0.15 at 40 | | A 10-block pilot would have sized 200 at once (40-block run wasted) |
| Fair oracle beliefs better? (382) | 50 | | | **Shadow beliefs on saved L1.1 states**: minutes, no tournaments |
| Fair oracle payout (382, dev) | 50 | +0.25, 0.16 | 2 | 10 blocks (~13 min) for dev; 50 only at confirmation |
| Replication (9970) | 50 | +0.29, 0.11 | 1 | Confirmation: justified. 19 blocks would give +-0.05; per-field rule needed more |
| Population: beginner bug | 50 (3 h) | | | **Shadow comparison** shows bias +0.13 and negative bits in minutes |
| Population payout | 50 | +0.23, 0.14 | 2 | 10-20 blocks |
| Bank: cold start, never separates | 50 (4.9 h) | | | **Offline identity replay on L1.1 histories**: weight on true program by hand number, minutes |
| Bank vs population | 50 | -0.12, 0.11 | 4 | 10-block pilot: -0.17, interval +-0.055, already decisive (~1 h, not 4.9 h) |

Estimate: the same conclusions were reachable with roughly 3-4 h of the ~14.5 h. The confirmation-sized runs were
used to explore (pop, bank), and two of the three findings that mattered most (the beginner bug, the bank cold
start) are belief properties that the shadow comparison would have shown before any tournament ran.

## Reusable work we recomputed

- **Beliefs on common states.** Every oracle arm drives its own trajectory, so nothing is shared. A shadow harness
  (L1.1 plays; every inference model computes its belief on the same decision; actions valued by counterfactual
  rollouts) answers "better beliefs?" and "better decisions?" on identical states at a fraction of the cost, and
  removes trajectory noise. Built next as the decision-value audit.
- **Fresh-program likelihoods.** Population and bank members are fresh instances: their pre-flop class
  likelihoods depend only on (program, public pre-flop sequence, position, stacks), not on the player. They are
  recomputed per decision, per seat and per arm. A cache keyed on that would cut pop/bank cost several-fold.
- **AIVAT scores** are cached per history file already (good); plain-policy histories were reused across arms (good).

## Cheap falsification tests each experiment should have had

- Oracle/inference: leak audit + shadow comparison on ~300 saved decisions per field (bias, error, bits, and
  whether the action changes), before any payout run.
- Identification: replay the identity update over saved histories; plot weight on the true program by hand.
- Payout effect: 10-block paired pilot; size the rest from its SD (`expgate.py size`), with a futility rule set
  in advance, never by watching intervals.
