# Thought records: worked examples (EXPLORATORY, dev seed 436)

Every number below comes from the agent's own decision process (E1-A rules, PPO s48 network), recorded when it acted. Counterfactuals re-run the same decision code with one belief changed and the same random draw. Outcomes are luck-inclusive and are not a judgement of decision quality.

## E1-A

### Why did you call that bet? (post-flop call)

Hand 0/1 (seed 436), decision 1. Betting: preflop: UTG folds, HJ folds, CO folds, BTN (me) raises to 2.5bb, SB folds, BB calls 1.5bb; flop: BB bets 6.46bb

| Stage | Recorded |
|---|---|
| Observation | flop, BTN, Kh Qc | Qh Ts 8h, pot 11.96bb, to call 6.46bb, 2 in hand |
| Interpretation | equity 72% (Monte Carlo, 150 samples, vs estimated ranges with post-flop narrowing); ranges: BB top 29% (low conf, 1 hands), keep 0.749 |
| Evaluation | price 35%, fold estimate 40%; rules: value raise: no (72% vs 75%); pot odds call: yes (72% vs 32%) |
| Decision | call (pot odds call) |
| Review | outcome 31.1bb; p1 showed 8c Kd (inside estimated range: True); folding instead: -2.5bb (exact) |

Template explanation: _Flop, BTN, holding Kh Qc on Qh Ts 8h; pot 11.96bb, 6.46bb to call. Action: call. Believed equity 72% against the estimated ranges (price 35%). BB put on the top 29% of hands (vpip (did not raise preflop), low confidence, 1 hands seen). Rejected value raise: equity 72% below its threshold 75%. Chose it because pot odds call applied: equity 72% >= threshold 32%. Hand result: 31.1bb (outcome, not decision quality)._

- Counterfactual, equity 10 points lower: **call** (pot odds call)
- Counterfactual, opponent ranges half as wide: **call** (pot odds call); equity recorded 72%, same range re-estimated 73%, changed range 65% (3000 samples, same random numbers); control (same range, re-estimated) -> call
- Counterfactual, opponent bluffs 30%: refused: E1-A has no estimate of how often an opponent bluffs; the nearest quantities are the opponent's aggression (agg -> keeps) and range width

### Preflop call against a raise

Hand 0/5 (seed 436), decision 0. Betting: preflop: UTG folds, HJ folds, CO folds, BTN raises to 2.5bb, SB folds

| Stage | Recorded |
|---|---|
| Observation | preflop, BB, 8c Kd | -, pot 4.0bb, to call 1.5bb, 2 in hand |
| Interpretation | equity 44% (Monte Carlo, 150 samples, vs estimated ranges); ranges: BTN top 34% (low conf, 5 hands) |
| Evaluation | price 27%, fold estimate n/a; rules: value re-raise: no (44% vs 58%); pot odds call: yes (44% vs 30%) |
| Decision | call (pot odds call) |
| Review | outcome -24.5bb; p5 showed Kh Qc (inside estimated range: True); folding instead: -1.0bb (exact) |

Template explanation: _Preflop, BB, holding 8c Kd; pot 4.0bb, 1.5bb to call. Action: call. Believed equity 44% against the estimated ranges (price 27%). BTN put on the top 34% of hands (pfr (raised preflop), low confidence, 5 hands seen). Rejected value re-raise: equity 44% below its threshold 58%. Chose it because pot odds call applied: equity 44% >= threshold 30%. Hand result: -24.5bb (outcome, not decision quality)._

- Counterfactual, raiser's range twice as wide: **call** (pot odds call); equity recorded 44%, same range re-estimated 39%, changed range 51% (3000 samples, same random numbers); control (same range, re-estimated) -> call
- Counterfactual, raiser's range half as wide: **call** (pot odds call); equity recorded 44%, same range re-estimated 39%, changed range 32% (3000 samples, same random numbers); control (same range, re-estimated) -> call

### Why did you bluff?

Hand 4/4 (seed 436), decision 1. Betting: preflop: UTG (me) raises to 2.5bb, HJ folds, CO folds, BTN folds, SB folds, BB calls 1.5bb; flop: BB checks

| Stage | Recorded |
|---|---|
| Observation | flop, UTG, 8c As | 4h Kh 6h, pot 5.5bb, to call 0.0bb, 2 in hand |
| Interpretation | equity 38% (Monte Carlo, 150 samples, vs estimated ranges with post-flop narrowing); ranges: BB top 43% (medium conf, 28 hands), keep 1.0 |
| Evaluation | price 0%, fold estimate 44%; rules: value bet: no (38% vs 49%); bluff spot: yes (38% vs 45%); bluff: yes (draw 0.39 vs p 0.59) |
| Decision | bet to 2.75bb (bluff / continuation bet) |
| Review | outcome 5.75bb; expected fold 44%, 0/1 folded; p1 showed Ad 7s (inside estimated range: True) |

Template explanation: _Flop, UTG, holding 8c As on 4h Kh 6h; pot 5.5bb, 0.0bb to call. Action: bet to 2.75bb. Believed equity 38% against the estimated ranges. BB put on the top 43% of hands (vpip (did not raise preflop), medium confidence, 28 hands seen). Expected opponents to fold to a bet 44% of the time. Rejected value bet: equity 38% below its threshold 49%. Chose it as a bluff at a 59% frequency (random draw 0.39). Hand result: 5.75bb (outcome, not decision quality)._

- Counterfactual, opponents fold 20%: **bet** (bluff / continuation bet)
- Counterfactual, opponents fold 70%: **bet** (bluff / continuation bet)

### Why didn't you bluff?

Hand 0/1 (seed 436), decision 3. Betting: preflop: UTG folds, HJ folds, CO folds, BTN (me) raises to 2.5bb, SB folds, BB calls 1.5bb; flop: BB bets 6.46bb, BTN (me) calls 6.46bb; turn: BB bets 21.64bb, BTN (me) calls 21.64bb; river: BB checks

| Stage | Recorded |
|---|---|
| Observation | river, BTN, Kh Qc | Qh Ts 8h 6d As, pot 61.7bb, to call 0.0bb, 2 in hand |
| Interpretation | equity 24% (Monte Carlo, 150 samples, vs estimated ranges with post-flop narrowing); ranges: BB top 29% (low conf, 1 hands), keep 0.624 |
| Evaluation | price 0%, fold estimate 40%; rules: value bet: no (24% vs 48%); bluff spot: yes (24% vs 45%); bluff: no (draw 0.33 vs p 0.00) |
| Decision | check (check) |
| Review | outcome 31.1bb; p1 showed 8c Kd (inside estimated range: True) |

Template explanation: _River, BTN, holding Kh Qc on Qh Ts 8h 6d As; pot 61.7bb, 0.0bb to call. Action: check. Believed equity 24% against the estimated ranges. BB put on the top 29% of hands (vpip (did not raise preflop), low confidence, 1 hands seen). Expected opponents to fold to a bet 40% of the time. Rejected value bet: equity 24% below its threshold 48%. Did not bluff: its bluff frequency here was 0%. Reason: check. Hand result: 31.1bb (outcome, not decision quality)._

- Counterfactual, opponents fold 70%: **bet** (bluff / continuation bet)

### Why did you fold?

Hand 7/5 (seed 436), decision 2. Betting: preflop: UTG folds, HJ folds, CO raises to 2.5bb, BTN folds, SB folds, BB (me) calls 1.5bb; flop: BB (me) checks, CO bets 2.75bb

| Stage | Recorded |
|---|---|
| Observation | flop, BB, 9s 5h | Js 3c Qh, pot 8.25bb, to call 2.75bb, 2 in hand |
| Interpretation | equity 13% (Monte Carlo, 150 samples, vs estimated ranges with post-flop narrowing); ranges: CO top 14% (high conf, 47 hands), keep 0.771 |
| Evaluation | price 25%, fold estimate 48%; rules: value raise: no (13% vs 75%); pot odds call: no (13% vs 22%) |
| Decision | fold (equity below price) |
| Review | outcome -2.5bb |

Template explanation: _Flop, BB, holding 9s 5h on Js 3c Qh; pot 8.25bb, 2.75bb to call. Action: fold. Believed equity 13% against the estimated ranges (price 25%). CO put on the top 14% of hands (pfr (raised preflop), high confidence, 47 hands seen). Rejected value raise: equity 13% below its threshold 75%. Rejected pot odds call: equity 13% below its threshold 22%. Reason: equity below price. Hand result: -2.5bb (outcome, not decision quality)._

- Counterfactual, equity 15 points higher: **call** (pot odds call)
- Counterfactual, opponent ranges twice as wide: **fold** (equity below price); equity recorded 13%, same range re-estimated 11%, changed range 14% (3000 samples, same random numbers); control (same range, re-estimated) -> fold

## PPO s48

### Why did you call that bet?

Hand 0/5, decision 3. Betting: preflop: UTG folds, HJ folds, CO folds, BTN raises to 2.5bb, SB calls 2.0bb, BB (me) calls 1.5bb; flop: SB checks, BB (me) bets 7.5bb, BTN calls 7.5bb, SB folds; turn: BB (me) bets 22.5bb, BTN raises to 90.0bb

| Stage | Recorded |
|---|---|
| Observation | turn, BB, 8c Kd | Qh Ts 8h 6d, pot 135.0bb, to call 67.5bb |
| Interpretation | equity vs random hands 53%; opponents: fold-to-bet min 40%, aggression mean 54%; last aggressor: agg 54%, fold-to-bet 40%, confidence 17% |
| Evaluation | fold 8%, check_call 92%; value -1.45bb |
| Decision | call (check_call, greedy (most probable legal action)) |
| Review | outcome -100.0bb; folding instead: -32.5bb (exact) |

Probe (afterwards): average 'opponent tendencies' -> P(chosen) 4%; average 'hand strength' -> P(chosen) 6%; average 'betting so far' -> P(chosen) 77%

Template explanation: _Turn, BB, holding 8c Kd on Qh Ts 8h 6d; pot 135.0bb, 67.5bb to call. Action: call. Equity vs random hands 53% (a reference input; the network has no explicit range estimate). Policy: check_call 92%, fold 8%; chose check_call. Probe (afterwards, not part of the decision): with average 'opponent tendencies' inputs, P(check_call) would be 4%. Hand result: -100.0bb (outcome, not decision quality)._

- Counterfactual, last aggressor folds to bets 80%: **check_call** fold 13%, check_call 87%
- Counterfactual, last aggressor very aggressive (agg 90%): **check_call** fold 5%, check_call 95%
- Counterfactual, equity vs random 20 points lower: **fold** fold 67%, check_call 33%

### Why did you bet with a weak hand?

Hand 1/0, decision 1. Betting: preflop: UTG raises to 2.5bb, HJ folds, CO folds, BTN folds, SB (me) calls 2.0bb, BB folds; flop: -

| Stage | Recorded |
|---|---|
| Observation | flop, SB, Td Jh | 7s 5d 2d, pot 6.0bb, to call 0.0bb |
| Interpretation | equity vs random hands 31%; opponents: fold-to-bet min 45%, aggression mean 45%; last aggressor: agg 45%, fold-to-bet 45%, confidence 0% |
| Evaluation | check_call 15%, bet_half 84%, bet_pot 2%, bet_2pot 0%, all_in 0%; value -0.23bb |
| Decision | bet (bet_half, greedy (most probable legal action)) |
| Review | outcome -5.5bb; folding instead: Nonebb (exact) |

Probe (afterwards): average 'price and stacks' -> P(chosen) 4%; average 'street' -> P(chosen) 7%; average 'betting so far' -> P(chosen) 36%

Template explanation: _Flop, SB, holding Td Jh on 7s 5d 2d; pot 6.0bb, 0.0bb to call. Action: bet to 3.0bb. Equity vs random hands 31% (a reference input; the network has no explicit range estimate). Policy: bet_half 84%, check_call 15%, bet_pot 2%, bet_2pot 0%, all_in 0%; chose bet_half. Probe (afterwards, not part of the decision): with average 'price and stacks' inputs, P(bet_half) would be 4%. Hand result: -5.5bb (outcome, not decision quality)._

- Counterfactual, opponents never fold (fold-to-bet 5%): **check_call** check_call 88%, bet_half 0%, bet_pot 12%, bet_2pot 0%, all_in 0%
- Counterfactual, opponents fold a lot (80%): **bet_half** check_call 3%, bet_half 97%, bet_pot 0%, bet_2pot 0%, all_in 0%

## LLM faithfulness check on invented answers

- "I called because my equity was 38% and the opponent bluffs 21% of the time." -> {'unsupported_numbers': ['38%', '21%'], 'ungrounded_concepts': [], 'grounded': False}
- "The agent did not estimate a bluff probability; it compared its equity with the price." -> {'unsupported_numbers': [], 'ungrounded_concepts': [], 'grounded': True}
