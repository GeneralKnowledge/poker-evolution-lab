# Adversarial gate: frozen specification (v1, 21 December 2026)

Plan: https://claude.ai/artifact/RCpFbcrySFWrLJjwtYwMKX. Approved by the user on 21 Dec 19:02 with the
adjustments below. A candidate must pass the Level 1 strength gates (frozen contract) and this gate against the
frozen Level 1 reference `e1b_hu` (PR 24). Strength and adversarial evaluation are reported separately.

**Order disclosure.** The reference's layer-1 probes (dev 45) and its X1/X2 edges (monitor 4610/4611) were run
before this file was frozen. Their definitions were written before those runs, and nothing in this file was
changed because of what they showed. X1 and X2 parameters were set from the probe results (that is their
purpose), with no search over parameters.

## General rules
- Every comparison is paired: same seeds, same deals, rotated seats, same fields or tables for candidate and
  reference. Probe comparisons use like-for-like samples: the same fields, seeds and blocks.
- Decided on confidence bounds, not point estimates. Every result reports the difference and its 95% interval;
  PASS/FAIL is derived from those, never reported alone.
- Non-inferiority is not a fix. A leak the reference fails stays reported as a failure for the candidate, even if
  the candidate is no worse. A candidate claiming to fix a leak must show that probe passing its absolute
  threshold and the matching exploiter's edge falling (upper bound of the change below 0).
- Seeds: exploiter training 10000 and above; development on dev 1-449 or monitor 3000-9899; candidate
  confirmations on fresh confirm seeds from 9906 upward. Results are reported per table and, for SNG measures,
  per stack band.

## Layer 1: leak probes (`research/leak_probes.py`)
Hand class = equity against one random hand on the current board (value >= 0.70, medium 0.45-0.70, weak below
0.45). This stays the gate metric for reproducibility. A secondary diagnostic, equity against the opponents'
estimated ranges, will be reported once range estimates exist; it does not affect the gate.

| Probe | Absolute threshold (Level 1 contract) | Candidate vs reference (non-inferiority) |
|---|---|---|
| P1 size -> hand class | max class excess <= 0.10 in bins with >= 200 bets | candidate's excess - reference's <= 0.02 (bootstrap 95% upper bound over blocks) |
| P2 deterministic patterns | 0 pure cells (>= 99.5%, >= 200 decisions) among the frozen intended-mix cells | no new pure cell |
| P3 over-folding (heads-up pots) | fold - (1 - MDF) <= 0.15 in buckets with >= 200 | candidate's excess - reference's <= 0.02 (upper bound) per bucket |
| P4 mix frequencies | realised in 99% binomial of intended | only if replay reproduces the exact decision-time RNG state (shown by identical actions on replay); otherwise "not measurable" |

Intended-mix cells are a candidate-level specification, frozen before the candidate is evaluated. Reference:
`experiments/gate/mix_spec_e1b_hu.json` (post-flop, no bet to call, weak or medium hand, betting and checking
both available). Strong value hands may bet predominantly, and hands with no credible betting purpose may check
predominantly; a cell fails only if it is listed and has enough observations.

## Layer 2: targeted exploiters (`poker/agents/exploiters.py`, `research/exploiter_eval.py`)
Frozen set: X1 size reader (raise_p 0.7, value_eq 0.80), X2 over-fold attacker (size 0.5, cont_eq 0.60),
X3 trap (strong 0.75), X4 = the deceptive set (profile:value, profile:bluffer, profile:switch, baitswitch,
showbluffer), each member in the exploiter slot. Public information only.

edge(X, T) = slot-0 result of [X, T, ...] minus slot-0 result of [balanced, T, ...], paired, cash 100 bb,
tables heads-up and six-max (X, T, random, station, tight, aggressive), bb/100.
Pass: upper 95% bound of edge(X, candidate) - edge(X, reference) below 10 bb/100, per exploiter and table.

## Layer 3: learned exploiter (`research/exploit_abr.py`), exploratory
A cash six-max measurement: the R1 harness and budget (fresh PPO exploiter from bc_s48, equal budget per target).
It is **not** evidence about SNG robustness. Provisional margin: upper 95% bound of the change in the
exploiter's edge below 100 bb/100. An SNG version comes later and must account for payout incentives, stack
depth and ICM; the cash exploiter is not transplanted.

## Later, not in the mandatory gate
- X5 behavioural observer: builds a probabilistic model of the target from public histories over many hands,
  including hands the target folded out of, and exploits what it finds. Added once X1-X4 are established.
- Transfer: whether an exploit generalises from one bot to a strategy class and to changing, human-like
  opponents (competent with occasional mistakes, tight turning impatient, aggressive turning passive).

## Amendment 1 (21 December 2026, user decision 19:27 on the grand-plan implementation check)
Source: https://claude.ai/artifact/CC8SQ7Lkz1JA1QMqD6WrT9 (findings G1-G6). Governing roadmap: the Poker AI grand
plan (M0-M8, H). This gate is M2's gate and the acceptance test for every strategic candidate after M2.

1. **P3 formula (G1, bug fix).** 1 - MDF = bet / (pot before the bet + bet) = to_call / pot, because the
   situation's pot already holds the bet faced. The first version used to_call / (pot + to_call), the caller's
   pot odds, and overstated the excess by 0.08-0.17. Fixed in 8a66f82; the reference's dev-45 result was re-run.
2. **Decided on bounds (G5).** `leak_probes.py` resamples tournament blocks (1,000 replicates; every field shares
   the block's cards) and decides P1 and P3 on the upper 95% bound. `--ref-hist` gives the bound of candidate
   minus reference on the same resampled blocks.
3. **Absolute ceiling for M2 (G3).** Besides non-inferiority, M2 passes only if, for every exploiter and table,
   the upper 95% bound of edge(X, candidate) is below 10 bb/100 in cash, and the SNG table below (4) shows no
   exploiter costing the candidate more than the per-field payout margin (0.05 buy-ins, upper bound).
4. **SNG exploiter table (G2), mandatory for M2.** Cash results stay diagnostics. Each exploiter X1-X3 takes one
   seat of a six-entrant SNG with the target and four field opponents (the frozen Level 1 fields); the control
   puts `balanced` in that seat on the same deals and rotations. Gate measure: the target's loss of payout return
   and of all-in-adjusted chip EV, (target with control) - (target with X), paired by block, by field and by
   stack band; the exploiter's own gain is reported beside it. Code: `research/exploiter_sng.py`.
5. **Confirm seeds (G6).** `exploiter_eval.py --confirm` accepts fresh confirm seeds 9906-9999 for frozen
   candidate runs; development stays on dev/monitor seeds.
