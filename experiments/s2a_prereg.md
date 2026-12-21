# Level 1 step 2A gate — pre-registration

Frozen Level 1 contract: https://claude.ai/artifact/77f2ZztjQXKND56jiuDMvf (frozen 2026-12-21 13:28).
Step 2A = one unified, immutable situation object, verified against PokerKit on every decision.
2A changes no strategy, so its gate is equivalence and integrity, not strength. No margins apply.

## Arms

- Reference: `e1b_hu` (frozen Level 1 reference), situation checking off.
- Candidate: `e1b_hu_sit` (same agent, builds the situation object before every decision, legal fallback on
  `SituationError`), with `POKER_SITUATION_CHECK` on: every decision of every player at the table is built
  and compared with PokerKit's state.

Fields: the nine E1-C fields (soft, competent, deceptive, Weak Player League x6). Plus cash six-max
(station, tight, aggressive, balanced, random), 100 decks.

## Gate (all must hold; one failure = Fail)

- G1 integrity: zero `SituationError` during play on every field (every seat's decisions, not only ours).
- G2 reconstruction: every decision of every stored candidate history rebuilt from the record alone
  (`sng/situations.py`: PokerKit replay, same `observe()`, `build`, `verify`) with zero errors.
- G3 identity: candidate and reference histories identical (sha256 of each history with the agent-spec list
  removed) and identical payout, on every field.
- G4 cash: identical cash results with checking on: per-block results (chips and all-in-adjusted), hands and
  decisions identical. (Amended after the dev run, before confirmation: summary floats such as
  `allin_avg_equity` can differ in the last bit because worker chunks merge in completion order.)
- Code-level (tests/test_situation.py, must pass in CI): bands non-overlapping; per-opponent effective stacks;
  8 injected fault classes each detected with the right kind; legal fallback (check if free, else fold) or
  controlled stop; replayed observations equal what agents saw; no card outside own hole + board in any
  situation record.
- Reported, not gated: wall-clock overhead of building + verifying.

## Seeds and size

- Development run: dev seed 44, 100 blocks (exploratory; may lead to fixes).
- Confirmation: seed 9904 (confirm2 block), 600 blocks per field (frozen Level 1 size), cash on 9904.
  Nothing is changed after the confirmation starts. Outcomes: Pass / Fail (no Unresolved: identity is exact).

## What a pass means

The situation object is authoritative and auditable for the reference agent: it agrees with PokerKit on
every decision seen, every stored decision can be rebuilt, and reading it changes nothing. It says nothing
about strength; 2B is the first step that changes decisions.

## Development result (seed 44, 100 blocks) — exploratory

All nine fields G1-G3 pass; 2.03M decisions rebuilt with zero errors; cash per-block identical (8,609
decisions). Overhead of building + verifying every decision: median +17% wall clock (results/s2a_gate_dev_44.json).

## Confirmation result (seed 9904, 600 blocks per field) — PASS

G1-G3 pass on all nine fields; G4 cash per-block identical. 12,094,785 decisions verified against PokerKit
during play and rebuilt from the stored histories with zero errors; candidate and reference histories
identical on every field. Overhead (reported only): median +17%; soft +45% and competent -2% are distorted
by other CPU work and a machine restart (the run stopped at 15:00 after soft and was resumed with --resume;
the same seed and code, finished fields kept). results/s2a_gate_9904.json.
