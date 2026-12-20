# Poker Evolution Training v1 (PET v1): specification

Status: specification only, 2026-12-20. No compute is spent on PET beyond the small first experiments in section 9,
and those start only after R1 has reported. It fits inside `docs/plan_poker_intelligence.md` (P1-P6); it is not a
parallel plan. Cash six-max 100 bb only; the SNG track has its own spec.

## 1. Idea in one paragraph

An evolving ecosystem, not one model playing itself. A population of measurable personalities, earlier
generations, exploiters of the current champion, deceptive switchers and external opponents generate decision
records. Three separate systems learn from them: an opponent reader (what will this player do, what do they hold),
a policy (a robust baseline plus a bounded exploit layer), and the population itself (which strategies survive,
which new ones to create). Nothing is promoted on win rate alone, and nothing trains on its own evaluation.

## 2. Architecture: three parts, kept separate

| Part | Learns | From | Never sees |
|---|---|---|---|
| Opponent reader | next-action distribution and hand range per opponent; population prior | opponents' public actions + cards shown at showdown | hidden cards, future cards, evaluation seeds |
| Policy | baseline strategy (PPO now, CFR/MCCFR from P3) + exploit layer driven by the reader | its own decision records with value/regret targets | hidden cards (except through the reader's beliefs) |
| Population | which policies to keep, mutate, or create to attack the champion | payoff matrix, fingerprints, leak reports | the policy's or reader's internals |

A personality's name and description live in metadata, never in the weights or the observation.

## 3. Personality schema

One JSON record per personality version, stored in `population/personalities/<id>@<version>.json` and in the
experience store's `agents` table (agent key = spec + artifact hash + probe fingerprint, as now).

```json
{
  "id": "sentinel", "version": 3, "name": "The Iron Sentinel",
  "description": "Selective, defends more than v1 and uses balanced calling ranges",
  "origin": "evolved",            // seeded | evolved | exploiter | weakness | external | historical | learned
  "parents": ["sentinel@2"], "created": "2026-12-..Z", "experiment": "pet-x4",
  "policy": {"kind": "genome-v2", "genes": {...}} ,   // or {"kind": "checkpoint", "sha256": "..."} or {"kind": "spec", "spec": "sharingan:8090"}
  "claims": ["vpip < pop_p25", "fold_to_aggression > pop_p75"],
  "fingerprint": {"protocol": "fp-v1", "hands": 12000, "values": {...}, "ci95": {...}},
  "status": "active"              // active | retired | rejected
}
```

**Fingerprint (protocol fp-v1).** Measured by a fixed probe: 2000 decks x 6 rotations against a fixed reference
table on monitor seeds 7000-7009, so every personality is measured the same way. Values: VPIP, PFR, 3-bet,
fold to 3-bet, aggression factor and frequency per street, c-bet, fold to c-bet, WTSD, showdown win, bluff
frequency (river bets/raises made with < 30% equity, computed by the simulator from hidden cards for measurement
only), value-bet thinness, bet-size histogram (6 pot-fraction buckets), VPIP by seat, multiway entry rate,
volatility (sd of bb per hand), and adaptation (change in VPIP/aggression after being raised twice in a row).

**Naming rule.** A name and description are accepted only if every claim is a checkable predicate on the
fingerprint (thresholds relative to the population's percentiles) and all claims hold with 95% confidence. A
personality whose behaviour drifts from its claims is renamed or the claim is dropped; names never stay on trust.
New names can be proposed by the system (including by an LLM), but only through the same predicate check.

**Distinctness.** Two personalities count as distinct if a classifier separates them from 200 hands of public
actions with at least 90% accuracy. The population report lists the distinct set; near-duplicates are merged.

## 4. Starting population (16-20, all from existing code where possible)

- The six M2 starting styles (genome v1, unchanged).
- New genome-v2 personalities on the same E1-A engine, adding genes for 3-bet frequency, sizing spread,
  speculative entry, trapping (slow-play strong hands) and a switch schedule: Sentinel, Predator, Gambler,
  Trapper, Station, Over-folder, and Chameleon (switches style every N hands or when it detects exploitation).
  Genome v1 and its results stay unchanged; v2 is a new kind.
- Observer: E1-A with the opponent reader at full weight (the existing `exploit` gene path).
- Deceptive: BaitSwitch and ShowBluffer (already in `adversaries.py`).
- Learned and frozen: E1-A, PPO s48, router fallback, R1 arms, earlier PPO checkpoints.
- External: SHARINGAN B-local (training opponent allowed; never the only teacher; evaluation uses separate seeds).
- Held-out styles H1-H3 stay out of training entirely, as now.

**Population coverage report (user, 2026-12-20 09:48Z).** Every training and validation population ships with
a coverage report that measures behavioural diversity, not the number of names: number of distinct archetypes (by
the classifier test above), pairwise fingerprint distances, the ranges covered on aggression/passivity, trap
frequency, bluff frequency, style switching, and the share of unusual or adversarial strategies. A population of
many near-identical personalities scores as narrow. Gaps against the validation population are listed before any
training run starts.

**Three separate populations for every training experiment** (R1 lesson): training opponents; validation
opponents (broader PET personalities, absent from training, used for selection and early stopping); fresh
confirmation opponents and seeds. Validation tests generalisation, not the training mixture.

## 5. Data format: the common experiment record

Builds on the M3 store (runs, agents, jobs, hands, shards). Adds what the user asked to retain for every
experiment, so P1, P2, P3 and PET share one record and evaluation data cannot leak.

**experiments** (new): experiment id, title, kind (training | evaluation), status (exploratory | confirmatory),
pre-registration file + commit (required when confirmatory), seed ranges used, code sha, created.

**runs** gain `experiment_id`. Run purpose already comes from the seed range (dev / confirm / heldout / monitor /
train) and is enforced.

**Decision rows** (shards), one per decision:
- identity: experiment, run, job, deck, rotation, street, decision index, acting agent key, personality id@version;
- information state of the acting player only: own hole cards, board, position, stacks, pot, full public action
  history, legal actions with sizes, public opponent statistics available at that moment;
- choice: chosen action, policy distribution when the agent has one, value estimate when available;
- counterfactual targets (optional): action values for each legal action from rollouts on the same deck, with the
  rollout count;
- outcome: hand payoff, all-in-adjusted payoff.

**Oracle columns** (hidden cards, future cards, deck seed) live in a separate table marked evaluation-only. The
training loaders cannot read it (a guard test, as for the M3 seed/deck columns), and the reader may only use
cards that were actually shown at showdown.

## 6. Self-play scheduler

Generations. Each generation has a pre-registered budget in hands and its own train-seed block.

- Tables: learner + 5 opponents drawn from the league by a fixed mixture (default: 30% current and earlier
  generations, 25% personalities, 15% exploiters of the current champion, 10% switchers/deceptive, 10% external,
  10% weakness-targeted). Within a class, opponents the learner is closest to even against are sampled more
  (prioritised fictitious self-play).
- Seats rotate every deck; duplicate decks are used wherever two candidates are compared.
- The scheduler reuses the M3 job queue (leases, resume, worker-count independence).
- Budgets start small (section 9); no run above 5M hands until X1-X3 pass.

## 7. Learning

- **Opponent reader** (= P2): Bayesian Dirichlet counts per opponent per context bucket, shrunk to a population
  model, with uncertainty; change-point detection for switches; range model over 1326 holdings updated by action
  likelihoods. A learned model only if it beats the Bayesian one on unseen opponents.
- **Policy**: PPO with a value baseline and all-in adjustment (never "reward the hands that won"); counterfactual
  action values for a sampled subset of decisions to reduce variance; imitation from teachers only with explicit
  provenance; CFR/MCCFR strategies from P3 once verified. Mixed strategies stay mixed.
- **Exploit layer** (= P5): deviation from the baseline proportional to the reader's confidence, bounded, falling
  back to the baseline when evidence is weak or a switch is suspected.
- **Population**: payoff matrix over the league, alpha-Rank for the meta-game, PSRO best responses (= R1-D / P4),
  quality-diversity archive over fingerprint dimensions so different strategies survive even with lower win rate,
  genome mutation for new personalities.
- **Weakness loop**: after each generation a leak report measures the champion's loss by situation class (facing
  frequent 3-bets, river aggression, multiway pots, big-blind defence, top-pair hands, short and deep stacks); the
  top leaks each get a weakness-targeted opponent (genome tuned to the leak, or a restricted exploiter).
- **Decision analyst**: structured hand reports built from simulator facts (available information, beliefs,
  alternatives with their estimated values, whether the reader was calibrated, how much was variance). Any
  language-model narration may only restate those numbers; it never decides what was a good decision.

## 8. Evaluation gates

| Gate | Measures | Pass |
|---|---|---|
| G1 reproducibility | replay and worker-count invariance of the generation | identical hashes |
| G2 personalities | fingerprints, claims, distinctness | claims hold; distinct set reported |
| G3 reader | log-loss, calibration, switch-detection delay on unseen opponents | P2 criteria |
| G4 strength | paired bb/100 vs frozen E1-A, PPO s48, router, SHARINGAN B-local (dev/monitor) | reported per board |
| G5 robustness | fresh ABR exploiter at the standard budget | not worse than parent by > pre-registered margin |
| G6 diversity | alpha-Rank support, distinct personalities, fingerprint spread | no collapse to one policy |
| Promotion | confirm or held-out seeds, pre-registered | strength and robustness boards both, separately |

Boards stay separate: raw strength, robustness, external, population, opponent prediction. Frozen E1-A and
SHARINGAN stay as benchmarks; held-out styles and seeds never enter training.

## 9. First experiments (small, instrumented)

- **X1 Personality population**: build the 16-20 personalities, measure fp-v1 fingerprints, check claims and
  distinctness. Pass: at least 12 pairwise-distinct personalities, every claim holds. Cost: about 1 h CPU.
- **X2 Data factory**: 200K hands from the population into the store with the common experiment record. Pass:
  replay exact, worker-count invariant, recording overhead under 15% median, oracle guard tests pass.
- **X3 Reader** (= P2.1): Bayesian individual vs population model on unseen opponents, including switchers and
  the router. Pass: P2 criteria, with switch-detection delay reported per switcher.
- **X4 Ecosystem pilot**: 3 generations, about 1M hands each, one learner from PPO s48. Measures whether
  generation n beats n-1 on the strength board without losing on the robustness board, and whether diversity
  holds. Exploratory; decides whether PET scales up.

## 10. Where PET sits in P1-P6

P1 gives the external benchmark; P2 is the reader; P3 gives the verified CFR baseline; P4 is the population
machinery; P5 is the exploit layer; P6 confirms. PET v1 is the training system those pieces run in. The final
P5/P6 ablation (from the user's 02:23Z review), on fresh opponents including switchers:

1. game-theoretic baseline alone;
2. opponent reader alone (best response to the reader's beliefs, where that is defined);
3. baseline + controlled exploitation;
4. the same three against opponents that change style mid-session.

The architecture counts as useful only if (3) beats (1) and (2) on fresh opponents without a fresh exploiter
gaining more than the pre-registered margin over (1).

## 11. Workstream D: deliberation and tools (added 2026-12-20 02:29Z, user direction)

A parallel architectural workstream; it does not delay P1-P3. The agent becomes
**policy + opponent model + tool system + deliberation controller + game-theoretic safety baseline.**
The research question: does an agent that chooses what to retrieve, what to compute and when to think longer beat
an otherwise identical agent with fixed computation, at equal average compute?

**Modes.** Fast mode (default, the learned policy, few or no tool calls) and thinking mode (bounded deliberation
for high-impact or unusual spots). Thinking mode is a computational process with logged, measurable outputs, not
a longer language-model chain.

**Tools (first set).** Opponent statistics (P2 counts), opponent beliefs (P2 ranges and action probabilities with
confidence), equity vs ranges (exists: `strategy/ranges.equity_vs_ranges`), action analyser (EV of each legal
action from sampled rollouts against the believed ranges), similar situations (experience-store retrieval, train
records only), strategy checker (baseline policy / CFR regrets from P3, deviation size). ICM is a separate
tournament-track tool. Each call is charged its **measured** CPU time (microseconds, logged), not assigned units;
the agent's budget per decision and per hand is set per experiment.

**Information boundary, enforced in the API.** Tools receive only the acting player's observation (`Obs`, already
tested to carry no hidden fields) plus the reader's public-information beliefs. Sampling tools draw unknown cards
from the cards the player cannot see, never from the real deck order or seed. A test asserts that every tool's
output is invariant to opponents' hole cards and the future board (the router's boundary test, extended).

**What already exists.** E1-A already calls two of these internally on every decision: range equity (150
samples) and opponent statistics (the `exploit` parameter). So "E1-A plus tools" would mostly measure E1-A
again. The first experiment therefore starts from a stripped baseline.

**D1 (first experiment, small).** All on paired deals, fresh opponents including switchers, dev/monitor seeds,
exploratory:
1. E1-A-lite: exploit = 0, equity against random hands, fixed samples;
2. + opponent statistics;
3. + range equity (= E1-A as it is today, fixed 150 samples);
4. + bounded thinking: the same **measured average CPU time per decision** as (3), but spent adaptively (less on
   routine spots, more plus an action-analyser rollout on large-pot or close spots), triggered by a simple rule
   first. The budget is calibrated on dev seeds before the comparison run.

(4) vs (3) at equal measured CPU time is the core test (equality is on CPU time, not sample counts: the action
analyser costs differ per sample). Report bb/100, CPU time per decision, sample counts separately, and the share of
decisions that entered thinking mode.

**D2.** A learned meta-controller (when to think, which tool, when to stop) trained on the D1 logs, against the
rule-based trigger.

**Shared vs specialised tools (the user's open question).** Recommendation: every agent gets the same toolbox and
the same budget rules; tool use is part of the evolvable genome (thinking trigger thresholds, budget split per
tool, stop rule). Specialisation is then measured, not designed: each personality's fingerprint gains a
tool-use profile (calls per tool per 100 decisions, thinking-mode rate, by street), and we test whether
distinct tool-use strategies emerge and whether they pay. A control arm with hand-designed specialists (for
example a range-reader and a simulator) checks whether designed specialisation does better than evolved. Reasons:
a shared toolbox keeps comparisons fair (no personality wins by having a tool others lack), and it matches how
the population evolves everything else. This needs D1 to show that tools help at all before it is worth running.

**Compute report (user, 02:42Z).** A standing output of D1 and later: where the agent spends its compute, broken
down by street, pot size (in bb buckets), opponent type (personality / fingerprint cluster), action complexity
(number of legal actions and sizes), estimated decision uncertainty (entropy of the policy and the reader's
confidence), and the gap between the two best actions' estimated values; together with whether the extra compute
changed the action and what that change was worth. No further expansion of D before D1 reports.

**Workspace.** Each thinking-mode decision writes a structured, inspectable record (state, opponent profiles,
ranges, tool results, candidates with values, confidence, final action) into the decision row of the common
experiment record, so the decision analyst (section 7) and later learning can use it.

**Fit with P1-P6.** P1 benchmarks at fixed compute budgets; P2 and P3 expose their models as tools; P4 lets
population agents carry different tool-use genes; P5 trains exploitation with tool-assisted decisions; P6 compares
fast and thinking modes under identical conditions.
