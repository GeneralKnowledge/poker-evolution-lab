# Poker Intelligence v1: Fullhouse reproduction plan + map of the "no restrictions" direction

Written 2026-12-20 ~21:5xZ after reading both repositories (shallow clones, no code run, nothing downloaded
beyond the repos themselves). Claims below are marked **verified** (read in the repo) or **not verified**.

## 1. What the references actually are

### Fullhouse Bot (advitrocks9/fullhouse-bot, head e504793, 2026-08-05)
- Licence: **MIT** (bot). Vendored engine uzlez/fullhouse-engine: **MIT** (Fullhouse Hackathon). Verified.
- Weights **are in the repo**: `data/deep_cfr_model.npz`, 590 KB: 51 -> 256 -> 256 trunk (LayerNorm,
  leaky ReLU), dueling value + 5 advantage heads (FOLD / CHECK_CALL / BET_50 / BET_POT / ALL_IN), ~110K
  parameters. No download needed. Verified.
- Method: external-sampling MCCFR traversals in a Numba game engine train the advantage net (Deep CFR);
  pure-NumPy inference; only hand-coded part is a <= 12 bb push/fold chart. Verified (README, code layout).
- Results table (v17 +22.41 [19.61, 25.21], held-out +19.89, v21 +22.66, v23 +23.73, v18 +12.39, v22 +10.48,
  v24 +12.49): **verified as stated in the README**, and the README itself says they are local-harness
  numbers against its own bot pool, not leaderboard results. Not paired deals (a paired evaluator came in
  v20). 15th of 64 in the final: **not verified** (author's screenshot only).
- Game: 6 seats, 10,000 chips, 50/100 blinds (100 bb), **400-hand matches with stacks carried over and busted
  players removed**, fixed blinds, scored by chip delta. So it sits between our two formats: not our
  100 bb-reset cash game, not our SNG (no escalating blinds, no payouts). Verified (harness/engine.py).
- Training defaults: 250 iterations x 100K traversals, 10K train steps, batch 8192; ran on a university
  HTCondor cluster plus Modal GPUs. **Hours not stated**: a timing probe is the only way to know our cost.
- Opponent pool: 3 tiers (competitors / adversarial / strong) + held-out `extra/`. `solver_hybrid` carries
  aggregated data generated from b-inary/postflop-solver (AGPL); data only, no solver code. Verified.
- Lesson worth keeping (verified, matches our own E2 negative): growing the action menu without growing the
  traversal budget made it worse (v22/v24); only representation changes helped.

### CFR-NLHE-6max (dberweger2017, head 2026-12-14)
- Licence **MIT**. Released models are **heads-up and three-handed only**; 4-6 players "experimental".
  The 3-player releases need >= 32 GB RAM and 35 GB disk (our cloud box has 16 GB). Verified (README).
- Slumbot: v0.5.5 HU 200 bb **lost** 19.67 bb/100 over 30K hands, 95% [-38.57, -0.76]. Verified (README).
  Value for us: methodology (model cards, frozen seeds, predeclared protocols), not a 6-max opponent.

### ReBeL, DeepStack (pyungar): not inspected yet. ReBeL's public code is Liar's Dice and archived (known);
treat both as later algorithm references, as you proposed.

## 2. How the "no restrictions" vision maps onto what exists

| Your programme / system | Already in the lab | New |
|---|---|---|
| A Game theory (CFR+, MCCFR, Deep CFR, ReBeL, PSRO) | P3 own CFR/CFR+/MCCFR, verified vs OpenSpiel on Kuhn/Leduc (PR 5); P4 PSRO planned | **Deep CFR at 6-max** (Fullhouse), search/re-solving |
| B Neural learning | PPO s48 (strong, exploitable), BC, PC2 general-vs-specialist plan | larger policy/value nets |
| C Opponent intelligence | P2 reader: per-opponent + change-point confirmed, faster detection not; B1 negative | hypotheses over archetypes with probabilities, range-strength messages, deception models |
| D Evolution / population | PET v1 spec, ABR exploiters (ABR3, D, ABR4 running), style switchers | full population training with counter-strategies |
| Tournament intelligence | SNG simulator + ICM0 (1060 PR 63), cash/SNG kept separate | three value heads: chip EV / ICM / finish distribution |
| Planning, search | none | depth-limited search over ranges |
| Diagnosis + LLM analyst | PR 8/9/11 ground truth, thought records (PR 10); LLM blind diagnosis NOT demonstrated | targeted training cases from diagnosed mistakes |
| Evaluation (ROI, finishes, chip EV, exploitability, robustness, calibration) | frozen-rule paired evaluation, ABR, held-out seeds | SNG ROI / finish distribution as primary |

## 3. Compute, honestly
- Here: 4 vCPU, 16 GB, no GPU. Our PokerKit simulation runs ~430 hands/s (~37M hands/day). "Billions of
  hands" is not possible here; Fullhouse's Numba engine is much faster than PokerKit, which is why it trains.
- Charter rule: PokerKit stays the rules authority; a fast simulator is allowed only after a verified
  PokerKit reference suite. Fullhouse's Numba game must pass that check before we trust training on it.
- GPU (laptop 1060 / Kaggle) is not authorised; a timing probe decides whether we need to ask.

## 4. Reproduction plan (each step reports before the next)
- **F0 Adapter (~1 h, cloud CPU)**: `fullhouse:` agent spec wrapping their shipped v17 weights and their
  NumPy feature encoder, fed only from our `Obs` (no hidden cards by construction; boundary test as for the
  router). Legality + determinism checks, then exploratory paired matches vs E1-A, router, s48 on dev tables.
- **F1 Reproduce their number (~1 h)**: run their own `scripts/bench.py bench` in their vendored engine on
  cloud CPU and compare with +22.41 [19.61, 25.21] (their pool, their harness).
- **F2 Timing probe (~30 min)**: a few Deep CFR iterations at reduced traversals; extrapolate the cost of
  the full 250 x 100K schedule on 4 vCPU. Decide cloud CPU vs asking for GPU.
- **F3 Engine cross-check**: replay their Numba game against PokerKit on the same decks (reference suite).
- **F4 Training arms** (your A-D, equal traversal budget, one variable each): A reproduce v17 recipe;
  B larger net; C + P2 reader opponent features; D + population opponents. Then retrain for our rules
  (100 bb cash; SNG with blinds/payouts), frozen-rule comparison on fresh seeds vs E1-A, router, s48,
  SHARINGAN, plus ABR exploitability.
- Later: CFR-NLHE-6max methodology for releases; ReBeL/DeepStack search.

Needs your go: F0-F2 run their code (MIT, already cloned, no downloads). Anything multi-hour or GPU is asked
separately. The 17:41Z "no new external checkpoints" rule: their 590 KB weights ship inside the repo; using
them needs your explicit OK.
