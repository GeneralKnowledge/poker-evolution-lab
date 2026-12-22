# Milestone status (grand plan M0-M8, H1-H3)

Status words (user, 21 Dec 20:49): **implemented** (code exists) / **smoke-tested** (runs, deterministic fixture,
behaves as specified on fixed inputs) / **experimentally validated** (a dev or confirmation experiment against
the frozen reference shows the claimed effect) / **accepted** (passed its frozen gate on confirmation seeds and
the user accepted it). A passing smoke test never proves an improvement and never promotes a candidate.

Frozen reference: `e1b_hu` (E1-B + heads-up seat fix, PR 24). Every candidate is compared with it on the same
seeds, seatings and deals. The larger objective is one strong six-player SNG player, not separate components.

| Milestone | Part | Code | Status | Evidence (dev seeds unless stated) |
|---|---|---|---|---|
| M0 foundation | situation object, replay | PR 22/24 | accepted (2A confirm 9904) | 12.09M decisions, 0 errors |
| M0 | decision receipts | poker/receipts.py | smoke-tested | dev 47: 75,187 decisions, R1-R5 pass |
| M1 sound vs weak | Level 1 gate runner | research/level1_gate.py | smoke-tested | reference dev 46: strength passes, P1/P3 fail |
| M2 hard to exploit | probes, exploiters X1-X3, SNG exploiter table, ABR | PR 25 | smoke-tested | reference: X1 costs +0.136 buy-ins (competent); ABR +134/+106 bb/100 cash |
| M2 | sizing policy 1, single size | e1b_hu_bal | experimentally tested, NEGATIVE | dev 50: P1 passes, pooled payout -0.03..-0.04 |
| M2 | sizing policies 2, 3 (mixed; opponent-sensitive) | e1b_hu_mix, e1b_hu_opp | mixed: frozen confirmation NOT CONFIRMED (9906/9907); opponent-sensitive: dev negative | mixed payout -0.041 [-0.049,-0.032], chips -5.1, X1 cost removed; see c2_mixed_sizing_result.md |
| M3 reads players | player model, styles, change detector | poker/reads/player.py, change.py | smoke-tested | change test 56: 5/142 changes caught, FA 0.03/100 hands |
| M3 | weighted 1,326 ranges + action model | poker/reads/ranges.py, actions.py | experimentally tested, gate NOT met | bench 51 (L1 fields, the fields the model was built against): holdings log loss 6.35 vs uniform 6.95 nats (8.7% LOWER = better than uniform), actions 0.939 vs stats-only 0.964, ECE 0.092; unfamiliar fields 57 (m5) / 58 (m7): no significant gain over uniform (-0.05 [-0.15,+0.06], -0.04 [-0.11,+0.04]); m7 actions worse than stats-only. Not accepted: the gain does not transfer |
| M3 | behavioural regimes + sizing read | poker/reads/regime.py | experimentally tested (dev), partial | tilt 29/37 caught (deep), short shoves not flagged; premium jammer, overbettor, switcher mostly missed |
| M4 uses reads | EV candidate (heads-up post-flop) | ev | experimentally tested, inconclusive | dev 52 x30: every field CI includes 0 |
| M4 | regime-aware candidate (shove reads, size reads) | evr | experimentally tested (dev), promising not established | lunatic tables 63: payout +0.085 [-0.004,+0.174], chips +2.6 [+0.9,+4.4] |
| M4/M6 | Stack- and Tournament-Aware Strategy foundation | poker/stack_geometry.py | smoke-tested | fixtures only |
| M4/M6 | stack-strategy test suite | research/stack_suite.py | smoke-tested, first run | dev 64: reference regret 0.021, ICM0 0.013; 77 vs short shove is the clearest reference leak |
| M4/M6 (R-B) | C3 shove response `e1b_hu_sc` | poker/agents/l1_shovecall.py | accepted 22 Dec as a NARROW reference correction: Level 1 reference L1.1 (L1.0 e1b_hu kept, immutable; experiments/REFERENCE_CHANGELOG.md); no overall-strength claim | payout -0.0001 [-0.003,+0.003] (non-inferior, no gain); ICM regret 0.0193 -> 0.0129, mistakes 165 -> 76; probes equal to reference. experiments/c3_shove_response_result.md |
| M5 copes with change | adversarial population + fixed twins + held-out mixtures | adversarial_pop.py, m5_fields.py | smoke-tested | |
| M5 | named behaviour scenarios | scenario_pop.py | smoke-tested | truth logged; fixed twins never change |
| M3/M5 | behavioural archetypes (10 profiles, triggers, truth, twins, shifts) + discovery test | archetypes.py, m3_archetype_discovery.py | experimentally tested (dev 68), discovery weak | pooled precision 0.40 / recall 0.71; one session flags true traits in 16-50% of sessions; style confounds |
| M6 whole tournament | stage report (ICM, payout, chip EV, places) | research/stage_report.py | smoke-tested | ref vs E1-A dev 46: gain mostly heads-up |
| M6 | deep six-player structures (150/200/300 bb) | sng/config.py | smoke-tested | deep200 ~118 hands per SNG vs ~60 standard |
| M7 outside our bots | human-like opponents from real histories, split by player | fit_humanlike.py, humanlike.py | smoke-tested | unseen players log loss 0.595 vs 0.726 strength-blind |
| M8 supervised table | supervisor, timeouts, faults, dry run | poker/supervisor.py, dry_run.py | smoke-tested | dry run 72: D1-D6 pass. A timed-out agent instance is retired (never joined or reused) and replaced at the next hand; a permanently hung agent no longer blocks play (D6). NOT ready for real tables: a hung thread cannot be killed, so decisions must move to a terminable process first |
| H1-H3 | analysis (participant clusters, hashed pre-registration), power | research/human_study.py | implemented | no human data |

No milestone M1-M8 is passed. Nothing here has been promoted.

## Milestone sequence from 22 Dec (user, 11:10)
| Priority | Milestone | Exit condition | State |
|---|---|---|---|
| 1 | L1.1 baseline integrity | reproducible, version-pinned reference | done (046ba09, c0fe674, ce23647; regression experiments/l1_regression_22dec.md) |
| 2 | Weighted-range v2 | beats uniform on held-out evaluation | MET 22 Dec by range v3, now named the FIXED-MIXTURE RANGE OBSERVER (experiments/range_v3_result.md): held-out −0.28 vs uniform on both field sets (previously observed failure populations, fresh seeds), beats current, calibrated 80.2/94.9%, no held-out type harmed. Observer only, frozen; not fed into L1.1 decisions without a separate strategy candidate. Per-player trust adaptation = unproven experimental component (dev-85 ablation: adds 0; action prediction does not track holding accuracy); trust weights are NOT a reliability measure. Open: which observable evidence predicts range accuracy (showdowns, with selection-bias correction); a fresh-population test should compare fixed vs adaptive. (v2 NOT ACCEPTED) |
| 3 | Trait observer v2 | recovers overlapping tendencies reliably | MET 22 Dec (experiments/trait_v2_result.md): held-out seed 9914 (unseen base styles and confusable pairs), after 5 SNGs pooled AUROC 0.89 vs style-only 0.69 and v1 0.64, calibrated (0.07), twins 4%, confusable false presence <= 8%. Observer only; simulator traits only. Does NOT recover complete trait profiles: joint naming of both traits in a pair at 0.5 is 0-35% (documented limitation, not a failed gate); sunk cost and good fold at chance; one SNG gives 0.72 |
| 4 | Change detection v2 | detects meaningful changes without confusing context | MET 22 Dec under the NARROWER claim: LOW-SENSITIVITY observer, not a reliable change alarm (21% detected in 60 hands, late onsets missed, slower than existing; tilt unresolved) (user card 14:35; experiments/change_v2_result.md): held-out 9915, false alarms stage-flat (late/early 0.80 vs existing 1.93), detection of large changes not worse than existing at matched false alarms (+0.057 [-0.003,+0.122]) and above chance (excess 0.085 [0.028,0.138]). No better/earlier detection claimed; absolute detection low (21% vs twin 12.5%), late changes undetected; observer only |
| 5 | Tournament strategy v2 (audit started 22 Dec 15:1x; observers stay logging-only) | frozen confirmation against L1.1; separate candidates (effective-stack shove ranges; SB response with BB to act) | not started |
| 6 | Human evaluation | independent evidence of transfer | later |
P7 self-play and tournament diagnostics runs alongside (separate thread, PR 27). L1.1 stays frozen throughout.
