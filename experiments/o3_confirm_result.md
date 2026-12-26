# O3-read confirmation on seed 9941: result

Pre-registration: `experiments/o3_confirm_prereg.md` (81a16d4, frozen TS reader, model sha256 c21bdc30…). Read-only;
L1.1 unchanged. 7 unfamiliar fields × 40 blocks × 6 rotations; 23,804 L1.1 facing-bet decisions scored
(12,675 of them in `mirror`). Per-row data: `/mnt/project-files/poker-p7/o3-9941/`.

## Decision under the frozen table: **pooled improvement but individual regressions → no promotion**

| Gate | Result | Pass |
|---|---|---|
| G1 size information, pooled (TS − T log loss) | −0.042 [−0.065, −0.017] | yes |
| G2 across fields (≥ 5 of 7 better, none significantly worse) | better in 2 of 7; **significantly worse in 4** (soft, deceptive, weak league, size deceivers) | **no** |
| G3 equity vs L1.1 (TS − L1.1 MAE) | pooled −0.027 [−0.031, −0.023], but worse in weak league (+0.103) and size deceivers (+0.024) | **no** |
| G4 vs any two cards | pooled −0.52 nats, but worse in weak league (+0.16) | **no** |
| G5 all-in optimism (|bias TS| − |bias L1.1|) | −0.103 [−0.107, −0.099]; L1.1 +0.131 → TS +0.029 | yes |
| Personality regressions | 12 of 23 opponent programs (below) | **no** |

**The pooled pass is carried by the mirror field.** Over half the scored decisions (12,675 of 23,804) are in `mirror`,
where every opponent is L1.1 itself, which has the strongest size tell we know of. Without `mirror` (11,129 decisions, six fields), reading size makes
ranges *worse*: TS − T +0.236 nats [+0.207, +0.265], and equity is slightly worse than L1.1's (+0.009 [+0.004, +0.014]).

## By field

| Field | Size info, TS − T (nats) | TS − L1.1 equity MAE | All-in bias L1.1 → TS |
|---|---|---|---|
| gen_soft | +0.068 [+0.015, +0.121] | −0.019 | +0.04 → −0.08 (n.s.) |
| gen_deceptive | +0.219 [+0.159, +0.277] | −0.014 | +0.08 → −0.02 |
| gen_weak_mixed | **+0.809** [+0.732, +0.891] | **+0.103** | +0.12 → +0.03 |
| gen_adv_deceivers | +0.256 [+0.207, +0.311] | **+0.024** | +0.11 → +0.02 |
| gen_heldout_a | +0.022 [−0.010, +0.055] | −0.034 | +0.09 → −0.04 (n.s.) |
| gen_heldout_b | −0.058 [−0.102, −0.008] | −0.033 | +0.16 → +0.06 |
| mirror (L1.1) | −0.286 [−0.295, −0.276] | −0.059 | +0.15 → +0.04 |

## By opponent program (TS − T log loss; heads-up equity MAE vs L1.1)

Size helps (significant): L1.1 itself −0.28, adv:adapter −0.29, adv:feeder −0.26, adv:drifter* −0.23,
adv:tilt* −0.22, adv:mistake −0.22, balanced −0.21, tight −0.14, profile:switch −0.11. For all of these, equity is
better than L1.1's by 0.03–0.08. (* in the fit data.)

Serious regressions:
- **Size makes the range worse, and the reader is worse than any two cards and worse than L1.1 on equity**:
  weak:fitfold (+1.26 nats, equity +0.17), weak:passive (+1.03, +0.20), weak:station (+0.92, +0.21), and
  **adv:sizer** (+0.70, +0.08), the deliberate size deceiver.
- Size makes the range worse: profile:bluffer +0.41, weak:beginner +0.29, aggressive +0.28, showbluffer +0.27,
  weak:lag +0.20, station +0.12.
- Worse than any two cards (size neutral): random, adv:randomiser.
- No gain, no regression: baitswitch, profile:value.

## What it means

- The dev finding was real but narrow. Bet size tells hands for opponents whose sizing follows strength the way the fit
  field's did (L1.1, the adversarial population's adapters and tilters, balanced and tight players). It misleads for
  opponents whose sizes mean something else: passive and calling players who bet big with weak hands, bluff-heavy
  profiles, and a player that sizes to deceive. A pooled size table confuses those players' habits with hand strength,
  which is the risk the user named before the run.
- The all-in part generalises: facing an all-in, the reader removes most of L1.1's optimism in every field
  (G5, and 5 of 7 fields individually), consistent with the main lab's P1 shover table.
- Action type alone (T, no size) is already far better calibrated than L1.1's ranges on unfamiliar fields
  (log loss −1.38 nats without mirror) with equity error equal to L1.1's: L1.1's range shape is the bigger
  calibration problem; size is the part that needs to be conditioned on the player.
- Per the frozen table, O3 is **not promoted** and no decision candidate is built from it. The per-personality pattern
  (large gains for some programs, large losses for others) is what the user's "player-conditioned sizing" row describes,
  so that is the natural follow-up if the user wants one: learn what size means for *this* player (from their
  showdowns and actions) before trusting it, and test on the same seven fields.

Files: `results/p7/o3/confirm_9941.json` (gates, fields, personalities), `results/p7/o3/score9941_*.json`.
