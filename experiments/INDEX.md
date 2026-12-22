# Experiments index

What has been tried, where the record lives, and what it decided. Negative and exploratory results stay
recorded here; their agent code does not enter the reference agent. (Layout agreed 21 December 2026:
main = frozen SNG reference; reliability layer = situation object and replay; research branches off the
reference; results kept even when negative.)

## The reference (on main)

| Part | Spec | Evidence |
|---|---|---|
| E1-A (frozen incumbent, never edited) | `mathematical` | M1 gate (PR 1) |
| E1-B confidence-aware post-flop calls | `e1b:conf,0.4` | PR 17 merged: +23.1 bb/100 competent, +0.8 weak, seeds 475-478 |
| Heads-up seat fix + E1-B = **Level 1 reference** | `e1b_hu` | PR 21 (seed 9903): vs E1-A pooled +0.209 buy-ins [+0.194, +0.224], all nine fields positive |
| Situation object, verified against PokerKit; decision replay | `poker/situation.py`, `sng/situations.py`, `e1b_hu_sit` | PR 22 / this layer (seed 9904): 12.09M decisions, 0 errors, histories identical, cash per block identical |
| Level 1 contract (margins, probes) | `research/slice_margins.py` | https://claude.ai/artifact/77f2ZztjQXKND56jiuDMvf (frozen 21 Dec 13:28) |

## Results-only records (open draft PRs; code stays on their branches)

| PR | Experiment | Outcome |
|---|---|---|
| 3 | ABR round 2, R1 robustness | R1-A and R1-C not demonstrated (held-out losses) |
| 5 | CFR, CFR+, MCCFR on Kuhn/Leduc | Matches OpenSpiel; toy games only |
| 6 | P2 Bayesian opponent reader | C1, C2 confirmed small; C3 faster detection not demonstrated |
| 7 | P1 SHARINGAN external baseline | No established difference (frozen rule) |
| 8 | Loss classification | Diagnostic, exploratory |
| 9 | Decision reliability (sanity checker, receipts) | Infrastructure, not merged |
| 10 | Thought records / counterfactuals | Infrastructure, not merged |
| 11 | E1-A belief calibration | Measurement |
| 12 | B1 opponent reader feeding E1-A | No demonstrated gain |
| 13 | Adaptive computation at equal CPU | No demonstrated gain |
| 14 | Bounded exploitation | Strength up, bound not met |
| 18 | E2-A cold start (SNG) | E1-B wins; adaptive E1-A and cold-start v2 no gain |
| 19 | E2-B opponent identification | Known types calibrated; open-set fails (confidence > 0.9 on unfamiliar) |
| 20 | Engine audit | Heads-up seat bug (fixed in reference), bet size = perfect tell, one-number ranges |
| 21 | E1-C (E1-B + HU fix + ICM0) | E1-B+HU adopted; E1-C not adopted (-0.035 vs E1-B+HU, NI fails 5 fields) |
| 22 | 2A situation object | Gate passed; carried into this layer |
| 23 | Heads-up short-stack CFR, Experiment 1 (check-down continuation) | Negative dev screen (push/fold -0.036, 8/9 fields worse); no confirmation |

Parked: E2-C open-set/change detection (branch claude/e2c-open-set, dev only), cold-start work, CFR tree
expansion under check-down continuation, the LLM analyst idea (user 21 Dec 18:36).

## Alien Poker Research track (user, 22 December 19:25)

Separate track; never changes an agent. Charter and hypothesis register: `experiments/alien_track.md`.
Seeds: dev 340-359, confirmation 9960-9969.

| Round | Record | Outcome |
|---|---|---|
| Dev 1 (discovery records, o2-9942 reference arm) | `experiments/alien_dev1_results.md`, `results/alien/` | Fingerprints weak but real (K=3, 17% of oracle); identity read early misleads later; program bank >> counts on familiar opponents, harmful on unfamiliar (repeats PR 19); "after a loss" regime = position artefact; switcher3 switch found, twin clean |
| Dev 2 (same records) | `experiments/alien_dev2_language.md`, `results/alien/ax3/` | Action line predicts next action 9x better than running stats (+0.023 nats; +0.078 facing post-flop bets), but it is initiative/line, a conventional variable; sequence says nothing about cards beyond action+size |

## Next programme (user, 21 December 18:49)

Reference (this layer) -> adversarial / exploitability gate for every candidate -> weighted ranges
(1,326 combinations per opponent) -> balanced sizing -> stack-depth switch (small, measured alone) ->
tournament logic revisited. Each is a separate promotion gate against the frozen reference.
