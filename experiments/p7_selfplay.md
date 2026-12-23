# P7 — Self-Play & Tournament Diagnostics

User, 22 Dec 11:19: bring self-play forward and make it a permanent part of the development and testing cycle,
beside the weighted-range research. Two different uses, kept apart:

- **Self-play for debugging**: find obvious strategic mistakes, strange behaviour, inconsistent decisions and
  tournament-level pathologies. Useful immediately.
- **Self-play for strength**: is a new player better than another? Needs much more care; nothing here promotes.

Code: `selfplay/` (outside `poker/`, `sng/` and `tournaments/`, so the game-code hash used by gate provenance does
not change). Tests: `tests/test_selfplay.py`. The Level 1 reference L1.1 (`e1b_hu_sc`) stays frozen throughout.

## Pipeline

| Stage | What | Where |
|---|---|---|
| Tournament execution | complete six-player SNGs, reproducible seeds, 6 seat rotations per block on the same cards | `selfplay/record.py` (same seeding as `sng.runner`) |
| Decision analysis | every decision of all six agents: what it knew (situation), believed (its own explanation: equity, price, opponent ranges, ICM numbers, reason) and decided (action, legal options) | `selfplay/record.py` (receipts from `poker/receipts.py`, joined to the replayed history) |
| Pathology detection | 4 per-decision + 8 pattern detectors; every flag is an **investigation lead, not proof** | `selfplay/detect.py` |
| Replay and diagnosis | each lead carries a first guess: strategic / observational / computational / unclear; the viewer replays the hand | `selfplay/viewer.py`, `selfplay/viewer.html` |
| Candidate experiments | candidate vs L1.1 on identical deals, seats and opponent seeds, per population | `selfplay/compare.py` |

## Populations (`python -m selfplay populations`)

Slot 0 is the agent under study (the candidate, else L1.1). Purpose keeps the three experiment types apart:
**diagnostic** (short runs, replay inspection), **evaluation** (full tournament evaluation), **adversarial**
(exploiters of the candidate; never mixed into the benchmark and never used for tuning, so we don't train the
player to beat the exact opponents used to judge it; `compare` refuses them unless `--adversarial`, and reports
them in a separate section).

| Population | Purpose | Seats 1-5 |
|---|---|---|
| mirror | diagnostic | five L1.1 (six identical references) |
| ref5_cand | evaluation | five L1.1 (identical to `mirror` when no `--candidate` is given) |
| lab_default | evaluation | four L1.1 + persona F (the user's seat table) |
| mixed_competent | evaluation | style:tight, style:aggressive, style:positional, style:adaptive, icm0 |
| competent_lunatic | evaluation | four competent + scn:overbettor |
| personalities | evaluation | personas A, B, C, D, F |
| overlapping | evaluation | five archetypes with overlapping traits |
| changing | evaluation | switcher, tilt, drifter, nit shifting to tilter at hand 25, tilt spiral (truth logged) |
| changing_fixed | evaluation | the fixed twins of `changing` (splits "beats the style" from "copes with the change") |
| exploiters | adversarial | x1 size reader, x2 over-fold attacker, x3 trap, adv:adapter, scn:targeter |

Personalities (`selfplay/personas.py`): A sound/conservative = style:tight, B aggressive = style:aggressive,
C loose caller = arch:sticky_with_big_folds, D deceptive sizer = adv:sizer, E competent context-sensitive = icm0,
F mixed tendencies = **new** `persona:F` (DepthShifter: careful deep, loose-passive in the middle, pressure when
short or as a big stack on the bubble; logs its switches as ground truth). None is rigid: the existing agents
read opponents or fire their traits on situations.

## Detectors (`selfplay/detect.py`)

Per decision: `allin_call_weak`, `overfold_strong`, `open_then_fold_short`, `ignores_evidence` (calls a shove from a
player who has only ever shown strong shoves — the user's example). Patterns: `limping`, `size_tell`,
`contradiction`, `short_stack_spew`, `big_stack_passive`, `wrong_target`, `stage_blind`, `no_adaptation`.
Thresholds are in the module docstring. They were set before the first run and not tuned on it.

## Report (`python -m selfplay report RUN_DIR`)

Per population, never one aggregate: buy-ins won (payout return, block CIs), first place, ITM, places, chip EV
(bb/100, all-in adjusted), ICM equity gained by stage, chips by position, net chips won from each opponent type,
all-in calls (true equity vs the cards actually held, vs price), prediction calibration (stated equity vs true
equity at all-in calls), behavioural adaptation around recorded opponent switches, exploitability (adversarial
populations only), pathology leads by detector and diagnosis.

## Viewer (`python -m selfplay view RUN_DIR`)

One self-contained HTML file (no server, no network). Pick a tournament, step through any hand action by action
(arrow keys), see stacks, bets, board and pot; for every decision of every agent see what it **knew**, what it
**believed** (its range for each opponent, equity, price, reason), what it **decided**, the leads on that
decision, and the ground truth it could not see (opponents' cards, their behavioural mode/traits fired that hand).
"View as" hides everything a chosen player could not see.

## Acceptance criteria (user's list) and status

Status words as in `experiments/STATUS.md`. A passing smoke test never promotes anything.

| Criterion | Status | Evidence |
|---|---|---|
| Reproducible six-player tournament execution | smoke-tested | same seed -> byte-identical records (test); seeding identical to `sng.runner` |
| All six agents' decisions recorded and replayable | smoke-tested | one entry per history action, receipts matched to the replayed history (assert per decision); receipts logging-only: 1 rotation per block replayed without receipts, identical digests (diag 300: 150/150 over 10 runs) |
| Seat rotation and paired-seed evaluation | smoke-tested | 6 rotations per block; `compare` swaps only slot 0 |
| Mixed opponent populations | implemented | 10 populations above |
| Automatic detection of suspicious strategic patterns | smoke-tested | 12 detectors; first run rediscovered the known open-then-fold and bet-size leaks independently |
| Reports by opponent type, position and tournament stage | smoke-tested | `results/p7/diag300/*.md` |
| Candidate vs L1.1 without automatic promotion | implemented | `selfplay/compare.py` (no promotion path; adversarial refused by default) |
| Tournament viewer (knew / believed / decided per decision) | smoke-tested | renders with no console errors (headless Chromium); `/mnt/project-files/poker-p7/diag300/` |

## First diagnostic batch (dev seed 300, 15 blocks x 6 rotations = 90 SNGs per population, exploratory)

Reports: `results/p7/diag300/`. Slot 0 = L1.1 everywhere. 3.5 minutes for nine runs on 4 cloud cores (ref5_cand without a candidate is identical to mirror and is now skipped by `diagnose`).

| Population | buy-ins won (slot 0) | 95% CI | chips bb/100 |
|---|---|---|---|
| mirror | 0.940 | [0.738, 1.142] | -9.1 |
| lab_default | 1.100 | [0.863, 1.337] | -6.2 |
| mixed_competent | 1.273 | [1.027, 1.519] | +15.4 |
| competent_lunatic | 1.353 | [1.106, 1.600] | +19.2 |
| personalities | 1.160 | [1.003, 1.317] | -9.7 |
| overlapping | 1.520 | [1.266, 1.774] | +32.7 |
| changing | 1.080 | [0.837, 1.323] | +5.5 |
| changing_fixed | 1.153 | [0.811, 1.496] | +13.8 |
| exploiters (adversarial) | 1.100 | [0.830, 1.370] | +29.4 |

Leads worth investigating (leads, not established mistakes):

1. **Equity overestimate at all-in calls.** Across populations, when L1.1 calls an all-in its stated equity of
   0.5-0.75 corresponds to a true equity of about 0.28-0.35 against the cards actually held (mirror, n=119;
   overlapping, n=136). Part of this is selection (it calls when its estimate is high), but the gap is large and
   agrees with the prediction bench (dev 48: widths worse than uniform, 99% ranges cover 67-75%). L1.1 fixes only
   the lone pre-flop shove; post-flop and multiway all-ins still use raise widths.
2. **Open-then-fold when short** (the known leak, found again without being told): 20 leads in 90 mirror SNGs,
   present in every population. Raises at 7-15 bb, then folds to a re-raise with 21-37% of its stack in.
3. **Bet size reveals hand** (the known P1 failure, found again): big post-flop bets shown down are 0-1% high
   card (n=753 in mirror).
4. **Same spot, different decisions** caused by Monte Carlo noise: e.g. 42o in the BB facing one raise at 60+ bb
   folded 18 times and continued 11; 55% of those decisions had stated equity within 0.04 of the price (150
   samples, standard error ~0.04; audit G9).
5. **Adaptation direction** (needs a control before believing it): when `scn:switcher3` turned aggressive (raise
   rate 18% -> 32%), L1.1's fold rate against it went UP (43% -> 54%); the other opponents folded less. The
   before/after split is confounded with tournament stage; next step is the same hand split on `changing_fixed`.

Seeds: P7 diagnostics use dev seeds from 300 (300 used here). No confirmation or held-out seed was touched.

## Follow-up (seed 301)

The four leads and the adaptation question were investigated with dedicated diagnostics (`python -m selfplay
investigate ...`): see [p7_investigations.md](p7_investigations.md). In short: the all-in equity gap is opponent-model
error (ranges too wide against all-ins and late-street bets), not Monte Carlo error or the calling rule; open-then-fold
is a small leak (0.1-0.8 bb per SNG); the size tell holds across all bets (about half of small bets are air, 6-7% of big
ones); Monte Carlo noise costs about 1 bb per agent per SNG against its own model; adaptation vs the fixed twin is
slightly in the right direction pre-flop, with no chip effect. Status stays smoke-tested.

## Next

- Separate, single-change experiments from p7_investigations.md (opponent model, short-stack open policy, sizing mix,
  precision), never bundled; none started.
- Use `compare` for every new candidate (weighted ranges v2 first) as a diagnostic beside its frozen gate.
- Grow the detector set from what the viewer shows us; each new detector states its threshold before its first run.
