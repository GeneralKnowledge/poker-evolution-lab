# E2-B: opponent identification and confidence calibration (pre-registration)

Frozen 2026-12-21 before seeds 9900/9901 (new confirmation block) were used.
Question: from what the bot actually observes, can it tell opponent types apart, how fast, and does its
confidence match its accuracy, including for opponent types it has never seen?

## Setup (`research/e2b_identify.py`)
- Observer `cold:0` (E1-A decisions + extra counters) in 300-hand cash sessions, five opponents drawn at
  random from the 15-type pool (soft fixtures, five styles, E1-A, four frozen profiles), seats rotating.
- Observed per opponent: (hits, chances) of vpip, pfr, agg, fold_to_bet, wtsd, cbet, fold_to_3bet,
  bets-when-checked-to, bet-then-fold. Snapshots after 10/20/50/100/200/300 hands.
- Classifier: naive Bayes, beta-binomial likelihood per type x statistic (between-player spread kept),
  fitted on train seeds 10001/10002 (150 tables each); likelihood temper tau chosen on train seed 10003
  by log loss (tau = 0.6 in the exploratory run). Baseline: plug-in binomial (point rates, tau 1).
- Open set (never trained on): profile:switch, baitswitch, showbluffer, profile:novel.
- Exploratory run: monitor seed 4530 (results/e2b_explore_4530.json).

## Confirmation
`--eval-seeds 9900 9901 --eval-tables 100` (open set: 25 tables per seed).
Criteria (all reported; each is a separate claim):
1. **Calibrated** (closed set): Bayes ECE <= 0.05 at every checkpoint.
2. **Better calibrated than plug-in**: Bayes ECE < plug-in ECE at every checkpoint.
3. **Speed** (descriptive): first checkpoint with family accuracy >= 0.75 and type accuracy >= 0.60.
4. **Knows what it doesn't know** (open set): share of open-set players with max posterior > 0.9 is
   <= 0.10 at every checkpoint. FAIL otherwise.
Families: loose-passive, tight-value, aggressive, regular (mapping in the script). Cash 100 bb only.
