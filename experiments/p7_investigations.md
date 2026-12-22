# P7 follow-up: explaining the four findings (diagnostic, smoke-tested)

Status: **diagnostic, smoke-tested**. Nothing here changes L1.1, feeds v3 ranges into decisions, or starts a
strategy candidate. Each finding below ends with the *separate* experiment it would justify; none is bundled.

Code: `selfplay/investigate/` (`python -m selfplay investigate {equity|openfold|sizing|instability|adaptation} RUN_DIR`),
writes `RUN_DIR/investigate_<kind>.json`. Results copied to `results/p7/inv301/`.

Data: dev seed **301** (fresh; seed 300 was used to find the leads). Six-player SNGs, seat rotation with paired seeds,
L1.1 (`e1b_hu_sc`) in every seat of interest. Runs: `mirror`, `mixed_competent`, `competent_lunatic`, `overlapping`
40 blocks x 6 rotations = 240 SNGs each; `changing` and `changing_fixed` 60 blocks = 360 SNGs each.
CIs are 95% cluster bootstrap over tournaments. All money is **chip EV in big blinds, not ICM**.

## 1. Equity: estimation error vs model error vs threshold error

Method. For a subsample of L1.1 call/fold/raise decisions facing a bet (every facing-all-in decision, 40% of other
pre-flop, 15% of other post-flop) three equities are compared:

- **a** stated: the equity the agent used (300 MC samples);
- **b** modelled: the same opponent ranges (recorded widths/keeps) at 1,000 samples (`equity_vs_ranges`, precise);
- **c** true: equity against the opponents' *actual* hole cards, exact enumeration when two or fewer board cards
  are missing, otherwise 4,000 samples. Not the hand result.

So a - b is Monte Carlo (estimation) error, b - c is opponent-model error, and the action vs b and the price is
threshold use.

| population | n | MC error a-b (mean / mean abs) | model error b-c | facing all-in b-c |
|---|---|---|---|---|
| mirror | 18,592 | +0.000 / 0.030 | -0.006 [-0.008, -0.003] | **+0.132 [0.123, 0.141]** |
| mixed_competent | 2,585 | +0.001 / 0.031 | -0.011 | +0.080 [0.053, 0.110] |
| competent_lunatic | 2,769 | +0.001 / 0.031 | -0.022 | +0.033 [0.012, 0.055] |
| overlapping | 2,294 | +0.002 / 0.030 | +0.006 | +0.141 [0.117, 0.166] |

Model error by street (mirror; other populations have the same sign pattern): pre-flop **-0.039** (underestimates),
flop +0.071, turn +0.150, river +0.165 (overestimates). By price: the largest overestimate is at cheap prices
(<0.20 of the pot: +0.10 mirror, +0.12 overlapping). By number of opponents: one opponent ~0 to +0.04, two or more -0.02.

By opponent type (the last aggressor): against `style:tight` the model overestimates (+0.044, +0.050 in two
populations); against `icm0` and `scn:overbettor` it underestimates (-0.03 to -0.05); against `arch:overconfident`
-0.024; against `ace_believer`, `impulsive_gambler`, `mixed_human` +0.03. The model's ranges are not tuned to who is
betting.

All-in calibration (mirror, binned by modelled b): b 0.3 -> true 0.22, 0.4 -> 0.25, 0.5 -> 0.30, 0.6 -> 0.38,
0.7 -> 0.42, 0.8 -> 0.63. Same shape in all four populations.

Threshold use is clean: when b is at least 0.05 above the required equity L1.1 continues 86-89%; when b is at least
0.05 below, 0.4-0.7%; near the threshold, 33-37%.

Heads-up all-in decisions, chip EV:

| population | calls n | believed | true [CI] | folds n | calling instead would have been |
|---|---|---|---|---|---|
| mirror | 1,645 | +16.6 bb | **+3.2 [1.8, 4.6]** | 1,344 | -5.3 bb |
| mixed_competent | 278 | +17.9 | +4.9 [1.3, 8.6] | 160 | -5.4 |
| competent_lunatic | 341 | +15.4 | +8.5 [5.3, 11.5] | 208 | -3.2 |
| overlapping | 262 | +17.3 | +4.6 [1.1, 8.4] | 174 | -8.0 |

Interpretation. The problem is **not** Monte Carlo estimation (mean error zero, mean absolute 0.03) and **not** the
calling rule (it follows its own equity almost perfectly). It is the **opponent model**: the ranges L1.1 assigns to
players who go all-in, or bet the turn and river, are too wide, so it overestimates its equity by 0.08-0.14 on
average when facing an all-in and by up to 0.2 in the 0.5-0.7 band. Calls still win chips on average, about a quarter
of what L1.1 believes, and half of them lose. Folds facing an all-in were correct. Pre-flop the bias is the other way.

Isolated experiment this justifies: **opponent-model correction only** (all-in / late-street ranges narrowed, e.g.
v3 ranges as a *read-only* second estimate first: measure b - c with them before letting them touch a decision).
No threshold change and no precision change in the same arm.

## 2. Short-stack open-then-fold: frequency and counterfactual EV

Method. Every first-in pre-flop non-all-in open (not from the BB) with at most 15 bb at the start of the hand.
The open line's chip result is compared with a modelled shove: fold equity and call outcome from the *observed*
call rate of the first player to act against a lone shove by that caller spec and shove depth (pooled `<=15`
band; "not estimable" when n < 20), equity against the caller's actual cards. Chip EV, first caller only.

| population | opens / SNG | faced re-raise | folded after open | open line [CI] | shove model | open - shove [CI] | bb lost in open-folds / SNG |
|---|---|---|---|---|---|---|---|
| mirror | 14.3 | 5.4% | 2.2% (76) | +0.83 [0.72, 0.95] | +1.46 | **-0.63 [-0.75, -0.51]** | 0.76 |
| mixed_competent | 1.9 | 14.5% | 5.2% (23) | +0.57 | +0.77 | -0.20 [-0.53, 0.12] | 0.23 |
| competent_lunatic | 1.9 | 17.5% | 3.9% (18) | +0.75 | +0.80 | -0.05 [-0.38, 0.26] | 0.18 |
| overlapping | 2.1 | 5.1% | 2.0% (10) | +0.88 | +0.57 | +0.30 [-0.06, 0.66] | 0.10 |

An open-fold costs about 2.4 bb each time, but it happens in 2-5% of short opens, so it costs 0.1-0.8 bb per
tournament. The open line itself is profitable everywhere. Only in `mirror` does the shove model clearly beat it,
where every caller is L1.1 (it calls a <=15 bb shove 87-89% of the time, which makes the
shove model sensitive to a few bands). In the three mixed fields the difference is not significant.

Interpretation. A real but small leak. Its EV depends on the opponents' re-raise and calling ranges, which differ
widely by population (calls of a <=15 bb shove: `icm0` 91-95%, `scn:overbettor` 12%, `style:tight` 18-29%).

Isolated experiment this justifies: **decision-policy correction only**, at <=15 bb: shove-or-fold instead of
open-raise (or "open only if the call-off after a re-raise is planned"), run on mixed populations, judged on payout
return. The shove model here is approximate (first caller only, chips not ICM), so it motivates the experiment;
it does not settle it.

## 3. Bet-size tell: bluff frequency over all bets

Method. Every post-flop bet L1.1 makes with nothing to call, whether or not it reached showdown. The hand is
classified from its own cards and the board (air / draw / pair / strong) and true equity against the opponents'
actual holdings. Bluff A = high card, no draw; bluff B = true equity < 0.30.

| population | small bets: n / bluff A (all) / bluff A (showdown only) | medium | big bets: n / bluff A (all) / (showdown only) |
|---|---|---|---|
| mirror | 4,634 / **54.7%** / 40.5% | 325 / 6.2% | 6,449 / **6.9%** [6.3, 7.4] / 4.2% |
| mixed_competent | 638 / 51.3% / 37.8% | 62 / 4.8% | 1,035 / 7.2% / 4.5% |
| competent_lunatic | 572 / 51.8% / 34.8% | 48 / 2.1% | 938 / 7.1% / 6.0% |
| overlapping | 646 / 52.0% / 39.5% | 44 / 6.8% | 1,060 / 5.9% / 4.6% |

Interpretation. The tell is real across **all** bets, not a showdown artefact: about half of L1.1's small bets are
air and about 6-7% of its big bets are. Bets that reach showdown understate the bluff share (a bluff that wins at once
never reaches showdown) and slightly understate the big one. Stable across four populations.

Isolated experiment this justifies: **sizing-policy correction only** (mix bluffs into the big size and value into the
small size at a fixed target ratio), tested first against the adversarial `exploiters` population (`x2` folds to big
bets) and kept out of the benchmark, then on the evaluation populations.

## 4. Monte Carlo instability on identical information states

Method. On a 5% sample of L1.1 decisions in 120 SNGs, a probe deep-copies the agent and replays the *identical*
observation 30 times with fresh sampling seeds, plus once at high precision (5,000 samples). The original agent then
acts exactly as recorded (replay digests: 120/120 identical, so the probe changes nothing). Noise cost is measured
in chips on the precise equity of the agent's *own* model (not the truth): for call/fold spots, the mean regret of
the 30 noisy actions minus the regret of the precise action.

| population | probes | unstable (modal share < 0.9) | flip rate | disagree with precise | equity sd | noise cost per call/fold spot [CI] | per agent per SNG |
|---|---|---|---|---|---|---|---|
| mirror | 1,873 | 16.9% [15.2, 18.6] | 5.7% | 6.1% | 0.034 | **+0.032 bb [0.014, 0.053]** | ~1.0 bb |
| mixed_competent | 273 | 16.5% [12.2, 20.8] | 5.6% | 5.8% | 0.034 | +0.060 [-0.018, 0.212] | ~1.6 bb |

Instability sits where the agent's own margin is thin: 80% of spots within 0.02 of the price are unstable, 65% within
0.02-0.05, 22% within 0.05-0.10, 4% beyond. Those near-tie flips cost almost nothing (by definition both actions are
worth about the same); the measurable cost comes from rarer flips at 0.05+ margins and from turn and river spots
(+0.29 bb per spot in mirror, n=80). (The seed-300 pilot's "0.06 bb" used a cruder proportional formula and is
superseded.)

Interpretation. A real calculation-quality issue, small in chips: roughly 1 bb per agent per tournament against its
own model. The 42o contradiction is mostly this, at near-ties, and so is nearly free.

Isolated experiment this justifies: **calculation correction only**: more samples (or exact enumeration where cheap)
on turn/river and when the margin is under 0.10, with everything else frozen. Expected gain is small; it is worth
running because it is cheap and clean, not because it is large.

## 5. Adaptation against the fixed twin

Method. `changing` and `changing_fixed` share seeds, seats and rotations; in the twin, each changing opponent is
replaced by its never-changing version. For every switch at hand 10 or later, the same hand H splits both runs.
For L1.1 facing that opponent's aggression: fold rate before H and after H+3, pre-flop and post-flop separately;
difference-in-differences (changing minus twin); chips won from that opponent after H. 852 switches.

| | changing before / after | twin before / after | DiD [CI] |
|---|---|---|---|
| opponent raise rate | 18.8% / 23.6% | 18.6% / 18.8% | +6.0 points |
| L1.1 fold, pre-flop | 75.8% / 59.8% | 75.3% / 63.2% | **-4.0 points [-8.0, -0.05]** |
| L1.1 fold, post-flop | 48.6% / 62.0% | 49.4% / 60.4% | +2.5 [-3.4, 8.2] |
| chips from that opponent after H | | | -0.30 bb [-1.03, 0.44] |

Per opponent (`adv:tilt` 88 switches, `fit_or_fold_nit -> tilter` 303, `scn:switcher3` 273, `scn:tilt_spiral` 188):
no difference is significant; chips vs `adv:tilt` +1.5 bb [-0.3, 3.6].

Interpretation. Seed 300's "folds more after the switch" was stage confounding: the twin shows the same post-flop
rise. After controlling for it, L1.1 folds slightly *less* pre-flop to an opponent who became more aggressive, the
right direction, by about 4 points (CI just excludes zero), and there is no chip effect. Caveats: the opponents'
aggression rose by only 6 points, so the test is weak; only 81 of 852 prefixes are identical up to the switch
(other agents diverge earlier), so the comparison is paired by seed, not by state.

Isolated experiment this justifies: none yet for L1.1. A stronger *test* first: opponents whose switch is larger
(e.g. tight -> maniac) and a twin table where only the switching seat differs, so prefixes stay identical.

## Caveats

- Chip EV throughout, not ICM. All-in and open-fold results in particular can differ under ICM near the bubble.
- Opponent type is the last aggressor's spec; multiway pots mix types.
- The open-fold shove model is approximate (first caller only, observed call rates, n >= 20 per band).
- Noise cost is against the agent's own model, not the truth.
- `ref5_cand` without `--candidate` is identical to `mirror`; it was not run here.
- One seed (301), exploratory. A clean experiment would pre-register its seed and rule.
