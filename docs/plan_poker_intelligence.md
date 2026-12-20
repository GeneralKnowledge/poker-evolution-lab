# Poker intelligence plan (P1 to P6)

Written 2026-12-20 from the user's 01:57Z direction: make poker the next major push, building on this lab rather
than a new project. Goal: an agent that reasons about ranges and opponents, plays a sound mixed strategy, and
exploits only as far as the evidence justifies, without becoming exploitable itself.

The research question for the first three milestones:

> Can our AI identify how an opponent plays, predict their decisions better than a simple population baseline,
> and use that to make better decisions without becoming exploitable itself?

## Where things actually stand (2026-12-20 ~02Z)

| Area | State | Evidence |
|---|---|---|
| PokerKit simulator, seeded duplicate decks, seat rotation | done | M0 tests; worker-count independent |
| E1-A mathematical agent | frozen incumbent | E1 gate |
| Population + held-out styles (H1-H3) | done | M2; held-out seeds 500-999 protected |
| Experience store (M3) | accepted on the median | replay 2400/2400, identical hashes 1 vs 4 workers + kill/resume |
| PPO s48 | raw-strength benchmark | sig ahead of E1-A on all 9 held-out cells (507-509); +446 vs router |
| SHARINGAN B-local (28 GB, MCCFR blueprint) | integrated, local server, adapter 0 errors | stage 1 + router |
| Router fallback (E1-A, SHARINGAN where E1-A looks weak) | confirmed +38 vs E1-A | prereg seeds 450-454/470-474 |
| Exploitability (ABR, exploratory) | E1-A +414/+384, s48 +303/+391, router +20/-15 (n.s.) | same budget, monitor 4100/4101 |
| R1 robustness (frozen prereg) | **running** | fresh exploiters 485/486: s48 +408, R1-A +423, R1-C +247 pooled; held-out still to run |
| SNG simulator + ICM0 | separate tournament track (SNG thread) | must not change cash results |

Two corrections to the review: the router's small ABR result means it is the *hardest* agent to exploit so far,
not a weakness; and R1 is running, with the exploitability half of R1-C already in (the win-rate half decides it).

The router is the robustness benchmark and PPO s48 the raw-strength benchmark. They stay on separate boards.

### Update 2026-12-20 ~18Z

| Area | State | Evidence |
|---|---|---|
| R1 robustness | closed: both arms NOT DEMONSTRATED | results/r1_report.json (PR 3) |
| P1 vs SHARINGAN B-local | "no established difference" for E1-A, PPO s48 and router under the frozen rule (all ahead pooled; all lose the 5xSHARINGAN table) | PR 7 |
| P2 opponent reader | per-opponent model and change-point prediction CONFIRMED; faster switch detection NOT DEMONSTRATED | PR 6 |
| P3 CFR/CFR+/MCCFR | matches OpenSpiel exploitability on Kuhn/Leduc | PR 5 |
| Decision reliability | checker v2 + receipts; E1-A post-flop belief over-optimistic (+8 to +16 pts, +20 when it thinks it is ahead); PPO s48 over-folds | PR 8, 9 |
| E1-A calibration layer | calibration error 0.114 -> 0.016; paired vs E1-A +15.5 [+4.6, +26.4] (exploratory) | PR 11 |
| Decision thought records | five-stage records, estimate/decide split of E1-A (bit-identical) | PR 10 (thought-process thread) |

## Fixed rules for every milestone

- PokerKit is the only rules authority. Cash six-max 100 bb and SNG are separate tracks; nothing in one changes
  the other's results.
- No hidden information reaches an acting agent: opponent models use actions and cards shown at showdown only.
- Seeds: dev 1-449, confirm 450-499 (prereg only, recorded before use), held-out 500-999 (never for fitting or
  tuning), monitor 3000-9999, train >= 10000. Free confirm seeds: 455-459, 465-469, 475-479, 487-499. Free
  held-out: 513+.
- Every confirmatory comparison is pre-registered in a committed file before it runs; screens are labelled
  exploratory; failed results are reported as failed.
- Winning against SHARINGAN is not proof of being unexploitable (its authors document exploits of the blueprint).
  Robustness is measured with best-response exploiters, separately.
- Cloud CPU only. No laptop or GPU work without the user's go. No new SHARINGAN checkpoint download: B-local stays
  the external opponent until the smallest useful larger checkpoint has been identified on paper.
- Play money only. No bot on any real-money site.

## Common experiment record

P1, P2, P3 and the training system share one record (details in `docs/spec_poker_evolution_training_v1.md`,
section 5): agent and checkpoint identity, opponent identity and version, seed and deal identity, the information
available to the acting agent, action and outcome, training or evaluation designation, exploratory or
confirmatory. Hidden cards live in an evaluation-only table that training loaders cannot read. Built in PR P2
(first to need it) on the M3 store.

## Milestones and PRs

Each PR is reviewable on its own. P1, P2 and P3 start together; P4-P6 depend on them.

### P1 External model challenge (PR P1)

Reuses: `poker/agents/sharingan.py`, `tournaments/runner.py`, `research/compare_challengers.py`.

- P1.1 Frozen external baseline. E1-A, PPO s48, router and (if it passes R1) R1-C each against SHARINGAN B-local
  under identical rules, deals and seat rotations: subject vs SHARINGAN in the same seat on the same decks, tables
  soft / styles / adversarial / 5xE1-A / 5xSHARINGAN. Confirm seeds 487-489, 1000 decks per lineup.
- P1.2 Exploitability of SHARINGAN B-local: ABR at the round-2 budget (3000 iterations), monitor seeds, untrained
  control. Exploratory.
- P1.3 Paper study (no download): which SHARINGAN-2 checkpoint is the smallest that is measurably stronger than
  B-local, size, licence, and what our storage can hold.

Accept when: adapter 0 errors / repairs / fallbacks; results bit-identical across 1 and 4 workers; per-table paired
differences with 95% CIs and a Holm-corrected worst-table test; results frozen in `results/p1_*.json`.

### P2 Opponent intelligence (PR P2)

Reuses: M3 experience store, `poker/agents/opponent_model.py` (Beta posteriors with population priors),
`adversaries.py` (BaitSwitch, ShowBluffer), held-out styles.

- P2.0 Opponent Intelligence Lab data: a parameterised opponent family with known parameters (VPIP, PFR,
  aggression, fold-to-bet, bluff frequency by street, bet-size preferences, position dependence) plus switchers
  that change parameters mid-session. Train opponents drawn from one parameter set, evaluation opponents from fresh
  draws and from the held-out styles. Recorded through the experience store.
- P2.1 Models, compared on the same unseen hands:
  - population model (one distribution per context bucket: street x position x facing-bet x size bucket);
  - individual Bayesian model (Dirichlet per opponent per bucket, shrunk to the population model; uncertainty
    explicit);
  - optional small learned model (same inputs), only if the Bayesian one leaves measurable error.
- P2.2 Range reasoning: per-opponent distribution over 1326 holdings, updated by the action likelihoods from P2.1.

Three headline measurements, each reported on its own (user, 02:23Z): next-action prediction on unseen
opponents (log-loss and Brier vs hands observed: 20, 100, 500, 2000, 20000); calibration (a predicted 70% action
happens about 70% of the time; reliability curve and calibration error); and switch-detection delay in hands after
an opponent changes style, per switcher type. Also: parameter-recovery error for known parameters; showdown-hand
log-likelihood under the inferred range vs the population range; and whether the model sees the router's
switching between E1-A and SHARINGAN as a change of behaviour rather than noise.

Accept when: the individual model beats the population baseline in log-loss from 200 hands on (CI excludes 0) and
is no worse at 20 hands; calibration error below 0.03; switch detected within a pre-registered number of hands;
range log-likelihood above the population range. Margins fixed in the prereg before evaluation.

### P3 Game-theoretic foundation (PR P3)

New `poker/cfr/` (own code, numpy). OpenSpiel 2.0.2 (installed, works on Python 3.13) is used only as an
independent checker.

- P3.1 Vanilla CFR, CFR+ and external-sampling MCCFR on Kuhn poker. Check against the known game value (-1/18
  for player 1) and OpenSpiel's exploitability.
- P3.2 Same on Leduc hold'em; compare convergence curves with OpenSpiel's CFR.
- P3.3 Regret-matching mixed strategies exported in a form the six-max agent can query; design note for six-max
  abstraction (card buckets, action abstraction), compared with SHARINGAN's published setup. No six-max solve in
  this PR.

Accept when: Kuhn exploitability < 1e-3 and value within 1e-3 of -1/18; Leduc CFR+ exploitability < 0.01 by
OpenSpiel's measure; MCCFR reaches the same tolerance with its budget reported; unit tests in CI.

### P4 Population competition (PR P4)

- PSRO on Leduc first, where NashConv is exact; alpha-Rank (OpenSpiel) on the meta-game.
- Then six-max PSRO with PPO best responses = R1-D (the R1 prereg already names it), league = PPO s48, E1-A,
  router, styles, R1 checkpoints, trained exploiters.

Accept when: Leduc PSRO NashConv falls towards 0; six-max meta-strategy's fresh-exploiter edge falls across
generations at equal budget, with held-out win rate kept within the R1 margin.

### P5 Exploitative intelligence (PR P5)

Robust base policy (router or the R1 winner) + P2 beliefs + controlled deviation (OX-Search style): deviate only
when the posterior is confident, with the size of the deviation bounded by the evidence; fall back to the base
otherwise.

Accept when: profit against known-leak opponents rises over the base (paired, confirm seeds) and a fresh exploiter
gains no more than a pre-registered margin over its gain against the base; no large loss against deceptive
opponents (BaitSwitch, switchers).

Central ablation (user, 02:23Z), on fresh opponents including mid-session switchers: game-theoretic baseline
alone; opponent model alone where defined; baseline + controlled exploitation; all three against switchers. The
combined system counts as useful only if it beats both components without a fresh exploiter gaining more than a
pre-registered margin.

### P6 Confirmation tournament (PR P6)

E1-A, SHARINGAN B-local, PPO s48, router, best R1 arm, the CFR-based policy, the adaptive P5 agent and the PSRO
population on fresh held-out seeds (513+), duplicate decks, seat rotation. Separate boards: raw strength,
robustness (fresh ABR), external (vs SHARINGAN), population tournament, opponent prediction.

### Workstream D: deliberation and tools (parallel, does not delay P1-P3)

Fast and thinking modes, a costed tool interface (opponent statistics, beliefs, equity, action analyser, similar
situations, strategy checker) with the information boundary enforced in the API, and a deliberation controller.
First experiment D1: stripped E1-A, then + opponent statistics, + range equity, + adaptive thinking at equal
average compute. Details, and the recommendation on shared vs specialised tools, in the spec, section 11.

## Cooperating specialists: experiments A-E (added 2026-12-20 17:41Z, user direction)

The agent is treated as a team of cooperating processes that produces one accountable decision: state
understanding -> specialists (ranges, equity/draws, betting, opponent reader, tournament/ICM) -> a decision
controller that balances strategic quality, bounded exploitation, uncertainty and computation -> action -> a decision
record. This is a set of questions inside this plan, not a new architecture: every arm is built from components that
already exist or are planned here, and every specialist design is tested against a single shared-policy baseline at
equal compute. Complexity is not evidence. Robust strategy first, bounded exploitation second.

Mapping onto existing work: range specialist = E1-A's range estimate + calibration layer (PR 11); equity/draws =
poker/strategy/equity.py; betting = sizing and fold-equity logic; opponent specialist = the P2 reader (PR 6);
tournament specialist = ICM in the SNG track only; coordinator = the deliberation controller of workstream D;
decision record = M3 store + receipts (PR 9) + thought records (PR 10). Hidden cards reach only evaluation and
training, never a live component; the opponent reader works from observed actions and shown cards only.

| Exp | Question | Arms (equal measured CPU time unless stated) | Builds on | First step |
|---|---|---|---|---|
| A | Does specialisation beat one general policy? | shared policy vs hard-routed specialists vs soft-gated specialists; same parameters, data, teacher and inference cost (router counted) | PC2 design (general vs street specialists) | needs training data: after B and C |
| B | Do specialists that exchange information beat isolated ones? | B1: range specialist with vs without the opponent reader's beliefs (opponent-conditioned calibration, the next step PR 11 points to); later B2: betting specialist with vs without range posterior | PR 6, PR 11 | B1 first (cheap, CPU) |
| C | Does spending more effort on hard decisions improve results per CPU-second? | fixed effort vs difficulty-allocated effort (more samples, range detail, specialists woken) at equal mean CPU; difficulty from information available at the time (pot/stack at risk, gap between top actions, belief uncertainty, unusual opponent aggression) | D1 in the spec, section 11 | D1 = C, second |
| D | Can opponent modelling add profit without making the policy exploitable? | robust baseline vs baseline + bounded exploitation (deviation limited by opponent-model confidence) vs unbounded; style switches (abrupt/gradual/repeated) from P2 | P5 ablation, ABR | after P3.2/P4 |
| E | Can recorded reasoning find mistakes and produce better training examples? | E1: blind diagnosis (an LLM reads E1-A and PPO s48 decision records without results; compared with the measured classifications of PR 8/9/11); E2: training on record-selected examples vs the same number of random examples | PR 9, PR 10 | with the thought-process thread |

Every experiment reports: cash bb/100 and SNG results separately (SNG only through the SNG track; ICM never touches
cash results); paired CIs over duplicate deals and seat rotation; exploitability (ABR lower bound) where measurable;
worst-table result (Holm); decision latency and total CPU; unfamiliar opponents and mid-session style switches.
Screens are exploratory; any promotion needs a pre-registered confirmation on fresh seeds. No new external
checkpoints or large downloads; Deep CFR stays a technique reference, OpenSpiel the CFR checker (PR 5), PokerKit the
rules authority.

Self-play populations (PET spec): personalities must emerge from behaviour and be shown distinguishable by the
opponent reader after enough hands, including on unseen opponents and mid-session switches. P2 shows separation and
fast prediction gains, but fast switch *detection* is not yet demonstrated, so D and the switching populations start
with that limit known.

Order: B1 -> C (= D1) -> D (with P5) -> A (with PC2) ; E runs alongside with the thought-process thread.

## Order and first experiments

1. Finish R1 (held-out evaluation running now) and report it against the frozen rule.
2. Start P1.1, P2.0/P2.1 and P3.1 together, as three PRs. CPU is shared (4 cores), so runs queue; P3.1 is cheap.
3. P2 and P3 results decide P5's design; P4 starts once P3.2 passes.

The training system these milestones run in (personalities with measurable fingerprints, data format, self-play
scheduler, learning, gates, first experiments X1-X4) is specified in `docs/spec_poker_evolution_training_v1.md`.

GPU: not before profiling shows a need; MCCFR is memory- and CPU-bound.
