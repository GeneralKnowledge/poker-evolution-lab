# SNG-ICM0: tournament context and an ICM-aware baseline

Status: **exploratory, dev seeds 35-38 only.** Nothing here touches held-out (500-999) or confirmation (450-499) seeds.
No neural policy, no GPU. E1-A stays frozen; ICM0 is a separate agent.

## What was built

- **Tournament context in the observation** (`Obs.tournament`, tournaments only, `None` in cash games): entrants,
  players left, prize list, places paid, buy-in, level, hand number, hands per level, hands left in the level,
  next level, total chips. With the existing `start_stacks`, `blinds`, `antes`, `sb`/`ante` fields this gives stacks
  in big blinds, positions and ICM equity. Cash-game observations and the C0 exact format are unchanged
  (`encode` still refuses tournament states), and the committed E1-A SNG baseline digests still reproduce
  (`test_e1a_sng_baseline_digests_unchanged_by_context`).
- **ICM moved to `poker/strategy/icm.py`** (`sng/icm.py` re-exports it).
- **`ICM0Agent`** (`poker/agents/icm0.py`) = E1-A plus two tournament-only rules:
  - push/fold when the effective stack is at most 12 bb and the pot is unopened or limped;
  - any all-in or big commitment decision (calling a shove, or putting in at least a third of the stack) is decided by
    expected tournament utility: ICM equity of each outcome (win, lose, chop; a player busted in the hand gets the
    prize for the place they finish in).
  - Opponents are modelled as chip-EV pot-odds callers against a position-aware shove range; all-ins are modelled
    heads-up. Everything else (postflop, deep-stack play, cash games) is E1-A unchanged, except the heads-up
    big-blind seat, which E1-A gets wrong (fixed in the subclass only).
- **Chip-EV twin** (`icm0_chips`): the same agent with chips as utility. It isolates the ICM term from the push/fold
  and commitment logic.
- **`hu` preset** (2 entrants, winner takes all) for testing heads-up separately.
- **Decision charts** from real PokerKit states (`sng/scenarios.py`, `research/sng_icm0_scenarios.py`):
  [icm0_scenarios.md](icm0_scenarios.md).

## Decision tests (tests/test_icm0.py, 11 tests)

| Case | Chips | ICM | What it checks |
|---|---|---|---|
| Push 10 bb, 6 left: UTG / CO / BTN / SB | 13 / 24 / 26 / 64% | 6 / 9 / 12 / 30% | wider later in position, ICM tighter |
| Push by depth, button: 3 / 5 / 8 / 12 bb | 64 / 44 / 34 / 26% | 32 / 18 / 14 / 10% | wider when shorter |
| Bubble: 20 bb BB calls 40 bb leader's shove | 13.7% | 0.5% | chip EV and ICM disagree |
| Bubble: 40 bb leader calls a 5 bb shove | 70.4% | 65.9% | big stack keeps calling short stacks |
| Short stack, 1.5 bb in the SB | 96% | 95-96% | survival is not excessive folding |
| Heads-up, BTN 10 bb shove / BB call 10 bb | 48 / 33% | 48 / 33% | ICM = chips heads-up |

At 6 left (3 paid of 6) the ICM shove ranges are much tighter than the chip ranges. That is the bubble-factor effect
the user asked to see, but with callers modelled as chip-EV players it may be over-tight; the realised results below
say it is not costing money against these fields, which is not the same as saying it is right.

## Realised payouts (slot 0, paired seats and cards, 95% CI over 6-seat blocks)

Payout return = prize / buy-in (6-max: 1.0 = break-even, field average 1.0; heads-up: winner takes 2.0).

| Table (seed, tournaments per agent) | ICM0 | Chip twin | E1-A | ICM0 - twin | ICM0 - E1-A | twin - E1-A |
|---|---|---|---|---|---|---|
| E1 table: 5 E1 opponents (35, 3,000) | 1.827 | 1.752 | 1.731 | +0.075 [+0.051, +0.100] | +0.096 [+0.063, +0.129] | +0.021 [-0.010, +0.051] |
| Mixed field (36, 1,800) | 1.209 | 1.063 | 0.950 | +0.146 [+0.102, +0.190] | +0.259 [+0.210, +0.307] | +0.113 [+0.066, +0.160] |
| Heads-up vs E1-A (37, 2,000) | 1.158 | | 0.996 | | +0.162 [+0.122, +0.202] | |
| Heads-up vs SHARINGAN (38, 2,000) | 1.510 | | 0.923 | | +0.587 [+0.544, +0.630] | |

Mixed field = E1-A, SHARINGAN B-local, tight style, aggressive style, calling-heavy genome (call -0.08, looseness 2.0).
SHARINGAN: 0 refusals / 0 fallbacks in 532K decisions over these runs.

Win rate and average finish point the same way (in `icm0_eval.json`). On the E1 table the twin wins more often than
E1-A (+4.2 pts) but cashes less, so its payout return is level; the ICM term is what turns more firsts into money.

Heads-up vs SHARINGAN needs a caveat: the B-local server has no antes and plays short-handed spots as a 6-max game
with phantom folds, so heads-up is far from what it was trained on. Treat +0.59 as "SHARINGAN is weak in this setup",
not as ICM0 being strong.

## Stronger opponents make the middle stage happen

| Table | tournaments reaching middle (ICM0 run) | slot-0 middle-stage hands |
|---|---|---|
| E1 table | 7 of 3,000 | 56 |
| Mixed field | 594 of 1,800 (33%) | 4,190 |

The mixed field gives a real middle stage (5-6 left with average stack under 25 bb). The E1 table still goes from
early straight to late, because the soft E1 opponents bust quickly.

## ICM estimate vs realised payout

`research/sng_icm_calibration.py` -> [icm0_calibration.json](icm0_calibration.json): every hand's `icm_before`, binned by
players left, against what that player was finally paid.

- Heads-up and 3 left: ICM matches realised payouts within about 0.05 buy-ins in every bin.
- Bubble (4 left): ICM **underestimates short stacks** (ICM 0.16 -> paid 0.27-0.32 in the mixed field; same in the
  milestone-1 6x E1-A histories) and slightly overestimates big ones (1.75 -> 1.71). Short stacks fold their way into
  the money more often than ICM assumes, because others tighten up around them.
- Stage-entry check: ICM0's realised payout minus its ICM equity at entry is positive in every stage of the mixed field
  (middle +0.27 +/- 0.09, late +0.22, heads-up +0.12), so the edge is earned through play after entering the stage,
  not just carried in from chips.
- Caveat: per-hand bins count hands, not tournaments; hands in one tournament are correlated, so the bin CIs are too
  narrow. The direction of the bubble error is consistent across all runs.

## Replay

All 22,400 new tournaments (1,339,234 hands) replay independently through PokerKit with 0 problems: [icm0_replay_check.json](icm0_replay_check.json). Full histories (69 MB) are kept outside the repo.

## Limits and next steps

- Callers are modelled as chip-EV, all-ins as heads-up; no multiway all-in ICM, no future-game simulation.
- One dev seed per table; no confirmation run. A promotion claim would need fresh seeds.
- The bubble calibration result suggests ICM0 is too willing to treat short stacks as nearly dead; an FGS-style
  correction or a learned equity model is a candidate, but only after the next milestone's ICM-delta vs payout reward test.
- Next per the user's plan: tournament neural policy on full trajectories (reward = change in ICM equity vs direct
  payout), then an SNG opponent population. The mixed field above is a usable seed for that population.

Reproduce: `.venv/bin/python research/sng_icm0_eval.py --port 8090 --blocks 500 --field-blocks 300 --hu-blocks 1000`
(about 20 min on 4 cores with SHARINGAN running), then `research/sng_icm_calibration.py` and
`research/sng_check_histories.py --out ...` on the histories.
