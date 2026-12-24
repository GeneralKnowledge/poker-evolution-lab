# L1.1 against outside AIs (dev, 2026-12-23)

Question (user, 23 Dec 20:15Z): every result so far compares our bot with our own earlier versions and opponents we
wrote. Put the frozen champion L1.1 (`e1b_hu_sc`) against outside AIs and say plainly whether it wins or loses.

Measurement only: L1.1 is unchanged. Dev seeds 420-422 (this thread's range 420-439). Exploratory: no prereg, no
promotion. Cloud CPU, no laptop.

## Opponents

| Opponent | Who built it | Format we played | How |
|---|---|---|---|
| **Slumbot** | Eric Jackson; ACPC 2018 heads-up winner, public free API | heads-up NLHE cash, 200 bb, 50/100 | live over slumbot.com, `research/external/slumbot.py` |
| **SHARINGAN-1** (B-local-2e10) | markokraemer/poker-sharingan, open-source Pluribus-method 6-max blueprint (Apache-2.0), 2e10 iterations | (a) six-entrant Sit & Go (our format), (b) 6-max 100 bb cash (its format) | local `sharingan-serve`, blueprint only, no search; `research/external/sharingan_sng.py`, `sharingan_cash.py` |

Not used: there is no other strong, runnable, pretrained NLHE bot (Pluribus/Libratus/DeepStack/ReBeL never released;
see the SHARINGAN repo's `arena/bench/EXTERNAL_BOTS.md` survey). SHARINGAN-2 (170 GB) does not fit this machine.

## Results

### 1. SHARINGAN-1, six-entrant Sit & Go (L1.1's own format) - L1.1 WINS

L1.1 alone with five SHARINGAN copies; control = six SHARINGAN copies on the same cards; edge = L1.1's payout in
slot 0 minus SHARINGAN's in the same slot, block by block (200 blocks x 6 seat rotations = 1,200 SNGs per lineup).

| seed | L1.1 payout return | edge vs SHARINGAN in the same seat (buy-ins/SNG) | old E1-A payout | E1-A edge |
|---|---|---|---|---|
| 420 | 1.153 [1.083, 1.222] | **+0.130 [+0.040, +0.221]** | 1.009 [0.946, 1.072] | -0.013 [-0.097, +0.071] |
| 422 (replication) | 1.196 [1.126, 1.266] | **+0.204 [+0.112, +0.296]** | not run | |

Where it comes from: equity gained per SNG by stage (seed 420 / 422) early +0.007/+0.014, middle +0.009/+0.009,
late +0.011/+0.048, **heads-up +0.125/+0.125**. Most of the edge is the heads-up finish, where SHARINGAN (a 6-max 100 bb
cash blueprint, no antes, no ICM) is playing outside what it was trained for. L1.1 wins 28-29% of SNGs (fair share
16.7%) but finishes 2nd only 6-9%.

### 2. SHARINGAN-1, 6-max 100 bb cash (SHARINGAN's format) - L1.1 LOSES

Seed 421, 3,000 decks x 6 rotations = 18,000 hands per lineup, all-in adjusted bb/100:

| hero | bb/100 at the table | edge vs SHARINGAN in the same seat |
|---|---|---|
| L1.1 | -19.0 [-31.0, -7.1] | **-18.8 [-34.9, -2.7]** |
| E1-A | -28.3 [-44.4, -12.2] | -28.1 [-47.6, -8.6] |

(No outside reference in the same seating exists: the SHARINGAN authors only report SHARINGAN alone against five copies of other bots.)

### 3. Slumbot, heads-up 200 bb - L1.1 LOSES

Main run (user's go, 24 Dec): **20,000 live hands, seed 423**, one agent instance throughout (its opponent model
learns from every hand). bb/100 with 95% intervals:

| | hands | raw | all-in adjusted |
|---|---|---|---|
| **seed 423 (main)** | 20,000 | **-55.4 +/- 29.2** | **-40.6 +/- 26.0** |
| seed 420 (pilot, 23 Dec) | 1,700 | -52.5 +/- 97.1 | -79.1 +/- 83.7 |
| both | 21,700 | -55.2 +/- 27.9 | -43.6 +/- 24.8 |

By seat (seed 423, all-in adjusted): big blind -67.3 +/- 37.7, button -13.9 +/- 35.8. By quarter of the match: -47, -73,
-27, -16 (+/- ~50 each; the trend is not significant).

Where the money goes (seed 423, all-in adjusted, share of hands -> contribution to bb/100): river showdowns 8.9% of
hands -> **-76.8**; hands Slumbot folds on turn/river +48; everything else about +3. Pots of 50 bb or more that reach
a river showdown are 278 hands (1.4%) and **-38.6 bb/100: the whole loss**. L1.1 builds or calls big river pots against
Slumbot's stronger river range, i.e. it pays off deep (the PUB finding "A calls where the oracle folds" at full depth).

For scale: GTO Wizard AI beats Slumbot by ~19 bb/100; the SHARINGAN HU blueprint got +14 +/- 66 over 2,400 hands.
Slumbot's `baseline_winnings` field is logged but not used: it is 0 on hands Slumbot folds pre-flop, so we cannot
confirm it is a valid control variate.
Format notes: cash observation (`tournament=None`), so L1.1's ICM shove-call fix is inactive (plays as L1.0). Style
seen in the pilot: button opens 74%, big blind folds only 3% to an open and 3-bets 14%.

## Verdict

L1.1 beats an outside, Pluribus-style AI at our tournament format by +0.13 to +0.20 buy-ins per SNG (two seeds), but
mostly because that AI is out of its depth heads-up at the end. In that AI's own format (6-max 100 bb cash) L1.1 loses
~19 bb/100. Against Slumbot, the one public strong heads-up bot, L1.1 loses ~41 bb/100 [-67, -15] over 20,000 hands,
almost all of it in big river pots.

## Reproduce

```bash
# SHARINGAN-1: weights from huggingface.co/markokraemer/sharingan-1 (B-local-2e10.plcp.part-00/01 + buckets-200.tar,
# sha256 cac8885131607607292f82794d870df4cb008a64a36863e0c2f105881151a264), server from github.com/markokraemer/poker-sharingan
sharingan-serve --blueprint B-local-2e10.plcp --buckets data/buckets-200 --sizing local --no-auth --no-search \
  --rate-rps 1000000 --rate-burst 1000000 --bind 127.0.0.1:8090
.venv/bin/python -m research.external.sharingan_sng --seed 420 --blocks 200 --out results/external/sharingan
.venv/bin/python -m research.external.sharingan_cash --seed 421 --decks 3000 --out results/external/sharingan
.venv/bin/python -m research.external.slumbot --hands 20000 --seed 423 --out results/external/slumbot/l11_seed423.jsonl   # ~5.2 h
```
Raw per-hand Slumbot log and run summaries are in `results/external/`.
