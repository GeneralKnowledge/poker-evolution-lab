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

### 3. Slumbot, heads-up 200 bb - not decided, leaning loss

1,700 live hands (cap: 30 minutes): raw **-52.5 +/- 97.1 bb/100**, all-in adjusted **-79.1 +/- 83.7**. Not
significant either way. Telling +/-25 bb/100 apart needs ~20,000 hands (~5 h at Slumbot's pace). Reference: the
SHARINGAN HU blueprint got +14 +/- 66 over 2,400 hands; GTO Wizard AI beats Slumbot by ~19 bb/100.
Slumbot's `baseline_winnings` field is logged but not used: it is 0 on hands Slumbot folds pre-flop, so we cannot
confirm it is a valid control variate.
Format notes: cash observation (`tournament=None`), so L1.1's ICM shove-call fix is inactive (plays as L1.0). Style
seen: button opens 74%, big blind folds only 3% to an open and 3-bets 14%.

## Verdict

L1.1 beats an outside, Pluribus-style AI at our tournament format by +0.13 to +0.20 buy-ins per SNG (two seeds), but
mostly because that AI is out of its depth heads-up at the end. In that AI's own format (6-max 100 bb cash) L1.1 loses
~19 bb/100. Against Slumbot, the one public strong heads-up bot, 1,700 hands point to a loss but cannot decide it.

## Reproduce

```bash
# SHARINGAN-1: weights from huggingface.co/markokraemer/sharingan-1 (B-local-2e10.plcp.part-00/01 + buckets-200.tar,
# sha256 cac8885131607607292f82794d870df4cb008a64a36863e0c2f105881151a264), server from github.com/markokraemer/poker-sharingan
sharingan-serve --blueprint B-local-2e10.plcp --buckets data/buckets-200 --sizing local --no-auth --no-search \
  --rate-rps 1000000 --rate-burst 1000000 --bind 127.0.0.1:8090
.venv/bin/python -m research.external.sharingan_sng --seed 420 --blocks 200 --out results/external/sharingan
.venv/bin/python -m research.external.sharingan_cash --seed 421 --decks 3000 --out results/external/sharingan
.venv/bin/python -m research.external.slumbot --hands 1700 --seed 420 --out results/external/slumbot/l11_seed420.jsonl
```
Raw per-hand Slumbot log and run summaries are in `results/external/`.
