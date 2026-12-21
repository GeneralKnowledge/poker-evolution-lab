# Poker Evolution Lab: engine audit (2026-12-21)

The question: as a complete autonomous Sit & Go player, what is implemented, what is partial, what is missing,
what has never been tested, and where does the next major investment pay most? Scope: `main` plus all 17 open
draft PRs (only PR 1 is merged). Two new probes were run (exploratory, monitor seeds 4590/4591,
`research/audit_probes.py`); everything else cites existing code and results.

Status words: **Done** (implemented and measured), **Partial** (works in a narrow form), **Missing**,
**Untested** (exists, never measured for what matters).

## Headline findings

1. **Heads-up seat bug (new, large, cheap to fix).** E1-A names seats as if seat 1 were always the big blind.
   Heads-up in PokerKit, seat 1 is the button / small blind. So heads-up E1-A believes its button is the big blind,
   applies the "raise the top 15% of the BB option" rule, and **folds 84% of its buttons** (334 of 400 first
   actions in the probe). E1-B, the cold-start agent, E2-C and anything else built on E1-A inherit it. ICM0 only
   overrides at 12 bb or less. In the E2-A confirmation SNGs, 98% of tournaments reached heads-up and the E1-A seat
   played 18-37K heads-up hands per 1,800 tournaments, roughly 20-40% of them deeper than 12 bb. First vs second place
   is 1.2 buy-ins. This was known for SNG (memory note "E1-A assumes seat 1 = BB, frozen, not fixed") but its size
   was never measured, and the sanity checker cannot see it (no equity is computed on that path).
2. **Bet size is a perfect tell (new).** In 3,000 six-max hands, every half-pot post-flop bet E1-A made with
   nothing called it was a bluff or continuation bet (131 of 133), and every pot-sized bet was value (414 of 414).
   Raises are value only, and it never bluffs into two or more opponents. Anyone who reads sizes beats it; this
   is the simplest explanation of the ABR exploiter's +384 to +414 bb/100 against E1-A.
3. **Range reasoning is one number per opponent.** A range is "the top X% of hands by heads-up preflop equity";
   after each post-flop action it keeps the top share of hands by *current made-hand strength* on this board. So
   bettors never hold draws or bluffs except by the keep floor, callers are modelled like bettors, and ranges are
   never capped or polarised. Measured consequences: post-flop beliefs over-optimistic by 8-16 equity points at
   competent tables (PR 9), and E1-A's biggest leak is competent-table post-flop calls (+18-22 bb per spot, PR 16).
   This confirms your priority 1.
4. **No agent combines what has been proven.** The best SNG evidence is spread over three agents that have never
   been put together: E1-B's calling (+0.04 to +0.11 per buy-in over E1-A, confirmed), ICM0's push/fold and ICM
   calls (+0.10 to +0.26 over E1-A, exploratory), the T1 payout-trained network (+0.10 over ICM0 on one table,
   screen). E2-A's best arm, E1-B, has no ICM layer at all.
5. **Exploitability is measured only for cash agents, and only by an offline learner.** ABR exists (lower bound,
   PPO exploiter trained against a frozen target). E1-B, ICM0, the T1 policy and every SNG agent: never measured.
   No exploiter adapts *during* a match, and none plays tournaments.
6. **Integration debt.** 17 draft PRs open; `main` does not contain the SNG simulator, ICM0, E1-B, the CFR code,
   the sanity checker, the opponent reader or the thought records. Experiments now branch from branches.

## 1. Core poker decision-making (E1-A, `poker/agents/mathematical.py`)

| Capability | Status | Evidence / limit |
|---|---|---|
| Rules, legality, all-ins, side pots, odd chips | Done | PokerKit is the authority; 20,400 SNGs replay with 0 problems |
| Preflop opening by position | Partial | Fixed 6-max widths x 1.6; fixed 2.5 bb open; no stack-depth change above 25 bb |
| 3-bet / 4-bet / blind defence | Partial | Value 3-bets by equity vs range; light 3-bet only vs high fold-to-3-bet; no 4-bet bluffs; BB defence = pot odds |
| Heads-up positions | **Broken** | Finding 1 |
| Pot odds / equity vs price | Done | Monte Carlo equity vs estimated ranges, margins per opponent count |
| Range reasoning | **Partial (weak)** | Finding 3 |
| Bet sizing | **Partial (exploitable)** | Two post-flop sizes, one per hand class (finding 2); no reasoning about how size changes the response |
| Value / bluff / semi-bluff | Partial | Bluffs only heads-up, only as a bettor; no bluff raises; no slow play except check-raise for value |
| Multiway | Partial | Higher thresholds per extra opponent; no multiway bluffing; equity vs all ranges is correct in form |
| Future streets | **Missing** | One-street equity vs price; no implied / reverse implied odds (except a 3-point suited bonus), no plan |
| Explicit EV of each action | **Missing** | Fold equity only scales bluff frequency; bet vs check never compared in EV |
| Risk management | Partial | SPR all-in shortcut; E1-B confidence gate; no "assumption may be wrong" fallback |

## 2. Strategic understanding and game theory

| Capability | Status | Evidence / limit |
|---|---|---|
| Defensible default strategy | Partial | SHARINGAN B-local blueprint as external reference (router uses it); E1-A itself is not one |
| Mixed strategies / balance | **Missing** in E1-A | Random bluff frequencies only; sizes reveal hand class |
| CFR / CFR+ / MCCFR | Done for toy games | PR 5, Kuhn and Leduc, matches OpenSpiel; nothing for hold'em |
| Best-response testing | Partial | ABR lower bound (cash): E1-A +384/+414, PPO s48 +303/+391, router ~0 short sessions but +58 [19, 97] with 150-hand sessions |
| Counterfactual evaluation | Done (offline) | Forced-action replay (PR 16), counterfactual replay (PR 9), thought-record counterfactuals (PR 10) |
| "Is an adjustment costing more than it earns" | **Missing** | D experiment's gate was baited; E2-C has the change signal but no cost monitor |

## 3. Opponent intelligence

| Capability | Status | Evidence / limit |
|---|---|---|
| Per-player statistics with uncertainty | Done | Beta posteriors, confidence |
| Type / family identification, calibrated | Done | E2-B: ECE <= 0.03, family 0.76 by hand 50 |
| Bluff estimates | Partial | Bet-then-fold + showdown evidence (E2-A); "bets when checked to" separates value 0.41 vs bluffer 0.72; not used for decisions in E1-B |
| Unknown types | Partial (dev only) | E2-C dev: overconfidence on unseen types 0.51 -> 0.06, but recall 0.33 at 100 hands |
| Change detection | Partial (dev only) | E2-C dev: abrupt changes median 21 hands, drift 103 hands, false alarms 0.04 per 100 hands |
| Opponent-specific ranges (hands per action) | **Missing** | Opponent stats only widen/narrow the one-number range |
| Modelling how opponents model us | **Missing** | |
| Relationships between players / table dynamics | **Missing** | E2-A table shrinkage only (no gain) |
| Does it pay? | Mixed | SNG: adaptive E1-A = static E1-A (E2-A); the gains came from caution (E1-B), not from reads |

## 4. Tournament intelligence (PR 2 branch)

| Capability | Status | Evidence / limit |
|---|---|---|
| SNG simulator, configurable blinds, antes, payouts | Done | 6 entrants, standard + heads-up presets, deterministic replay |
| ICM | Done | Exact Malmuth-Harville; known to undervalue short stacks on the bubble (0.16 vs ~0.3 paid) |
| Push/fold, ICM calling | Partial | ICM0 at 12 bb or less and for commitment calls; all-ins modelled heads-up |
| Bubble, stack pressure, big stack vs short stack | Partial | Only through ICM in all-in spots; no pressure play |
| Future tournament equity (beyond ICM) | **Missing** | No future-game simulation |
| Payout structures | Partial | 50/30/20 and winner-take-all heads-up only |
| Learned tournament policy | Partial | T1 screen: payout-reward PPO +0.10 over ICM0 on one table, not confirmed |
| Final table / table breaking | Not applicable now | Single-table six-entrant target; table breaking only matters for multi-table play |

## 5. Learning, memory and adaptation

| Capability | Status | Evidence / limit |
|---|---|---|
| Hand memory | Done | Obs history, decision receipts (PR 9), thought records (PR 10) |
| Player memory | Partial | Counts per session; no decay; E2-C reset on change; no memory across sessions |
| Table memory | Partial | E2-A table mean only |
| Tournament memory | Partial | Tournament fields in Obs; no cross-tournament memory |
| Long-term strategic memory | Partial | Experience DB, preregs and results in the repo, project memory; the agent itself learns nothing between sessions |
| Provenance | Partial | Training data and teachers carry provenance (M3); the agent's beliefs do not say whether they came from a showdown, an inference or a prior |
| Learning from decision quality, not outcome | Partial | Labels separate decision quality / outcome / hindsight (PR 9); nothing trains on them yet |
| Learned policies | Done, with caveat | PPO s48 strongest cash policy (+446 vs router) but exploitable; R1 robustness training failed |

## 6. Operational autonomy and supervision

| Capability | Status | Evidence / limit |
|---|---|---|
| Correct state, legal actions, all-ins, side pots | Done in simulation | PokerKit; replay verified |
| Detecting impossible or inconsistent state | Partial | Sanity checker (PR 9): legal/state/probability/decision/risk checks, ~0 issues in 138K decisions; no position-consistency check (missed finding 1) |
| "If unsure of the state, don't guess" | **Missing** | Nothing outside the simulator exists yet |
| Recovery after disconnects / interrupted hands | **Missing** | Not needed in simulation; required before any real game |
| Pause, stop, session budgets, authorised limits | **Missing** | E2-F not started |
| Decision logging and replay | Done | Histories, receipts, thought records, belief log |
| Visible explanation of current assumptions | Partial | Thought records explain single decisions; nothing summarises "what I currently believe about this table" |

## Status of the earlier open items

| Item | Now |
|---|---|
| M3 equity-reuse / recording overhead gate | Accepted on the median (6.2% compute, worst round 22.4%) |
| Reverse SHARINGAN fallback (router) | Confirmed +38 vs E1-A; robust to short-session attackers, exploitable (+58) with 150-hand sessions |
| PHH data audit | Pluribus subset replays 10,000/10,000; Zenodo sample assessed; full 1.86 GB HandHQ fetch never done |
| Independent exploitability | ABR tool and four rounds done for cash agents; nothing for E1-B, ICM0 or SNG agents |

## Ranked gaps

Impact = expected effect on SNG payout or exploitability. Effort is thread time; compute is cloud CPU.

| Rank | Change | Impact | Effort | Compute | Regression risk |
|---|---|---|---|---|---|
| 1 | Heads-up seat fix, as a new version (E1-A stays frozen) | High, cheap | 1 h | ~30 min SNG | Low (heads-up only) |
| 2 | Integrated tournament agent: E1-B + heads-up fix + ICM0 layer, vs each part | High | 2-3 h | ~1-2 h | Low, measured part by part |
| 3 | Range engine: weighted 1,326-combo ranges updated by an action model per street (population prior, then per-type and per-player), draws and bluffs kept in betting ranges | Very high | 1-2 days | a few hours | Medium: touches every decision |
| 4 | Balanced sizing: size chosen by situation, not by hand class; value and bluff share per size; bluff raises and multiway bluffs | Very high on exploitability | 0.5-1 day | ABR runs | Medium |
| 5 | Exploitability as a gate for every candidate: ABR in cash plus a new SNG exploiter, and an online adaptive adversary | Very high (measurement) | 1 day | 2-4 h per agent | None (measurement) |
| 6 | Explicit EV per action incl. fold equity and next-street consequences | High | 1 day, after 3 | moderate | Medium |
| 7 | E2-C confirmation (unknown + change) and its decision gate | Medium | 2-3 h | ~1 h | Low |
| 8 | Belief provenance and decay | Medium now, high for deployment | 0.5 day | none | Low |
| 9 | Operational layer (state reconciliation, pause/stop, budgets, supervision view) | Essential before real games, zero for strength now | days | none | None |
| 10 | Merge wave for the 17 draft PRs | Enabler | your review | none | Low |

## Recommendation

Not E2-C next. The evidence says the base player, not the opponent model, is the binding constraint: in SNGs
the adaptive and static E1-A finish the same, the gains so far came from caution and tournament logic, and two
basic leaks (heads-up positions, size tells) dwarf anything a better read could add.

1. **Quick wins first (same day):** the heads-up fix, then one integrated tournament agent (call it E1-C:
   E1-B + heads-up fix + ICM0), each measured against its parts on SNG dev seeds, then confirmed on fresh seeds.
   This becomes the reference every later change has to beat.
2. **Next major investment: range-based decisions with balanced sizing (ranks 3, 4 and 6 as one programme), with
   exploitability (rank 5) as a standing gate.** Range engine first, judged on calibration (belief error at
   competent tables) and SNG payout; then sizing, judged on ABR exploitability not rising. Each step is one
   isolated change against the frozen previous agent.
3. **E2-C stays parked** with its dev results; its change detector becomes valuable once the range engine
   consumes per-player action models (a stale action model is exactly what change detection protects).
4. **Operational autonomy** goes on the plan as a required gate before progression step 3 (private games), not
   as current work.

Ask: a merge wave for the draft PRs (they are yours to merge), at least PR 2 (SNG) and PR 17 (E1-B), so new
work starts from `main`.
