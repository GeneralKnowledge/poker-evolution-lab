# Trait observer v2: pre-registration (milestone 3). FROZEN 22 Dec before any held-out data was generated

Exit condition (user, 22 Dec 11:10): recovers overlapping tendencies reliably. Audit: experiments/trait_audit.md.
User chose (card, 13:00): judged over several sessions per player.

## Population (mixed-trait players, generated, never hand-picked)
- A mix player = base style + 2-4 traits with strengths drawn uniformly from 0.2-0.8 (state traits keep the
  profile trigger parameters), plus its trait-free twin. Truth = strength >= 0.3 (as v1).
- Training: base styles tight, aggressive, bluffer; any trait pairs except the held-out pairs.
- Held-out: base styles positional and adaptive, and trait pairs never generated in training:
  (fear, fit_or_fold), (overconfidence, sunk_cost), (concealment, fear), (tilt, ace_attachment).
  These are the confusable pairs from the audit, so held-out tests overlap directly.
- A player keeps its traits for 5 SNGs (deep200, same table layout as the audit); its reads carry over.

## Observer v2
Per player, per trait: posterior over strength on a grid 0, 0.1, ..., 0.9. Each public event with a trait's
public trigger context updates it with P(action | strength, context, style) = (1 - s) P_base + s P_dev, where
P_base is the untraited action rate in that context fitted on training twins and competent players, by observed
style band (VPIP/PFR), and P_dev the trait's deviation action. Showdown cards add the card-conditioned
situations as COMPOSITION events among shown hands (e.g. of shown hands that called a pre-flop raise, the share
that are non-premium aces); their rates are fitted on the training population's shown hands, so the showdown
selection sits inside the fitted rates instead of being ignored (amended from the draft, which said the showing
probability would be modelled explicitly). Only traits whose mechanism can move an event get an effect on it.
Code poker/reads/traits_v2.py, driver research/trait_v2.py.

## Baselines
B0 prevalence (training trait frequency), B1 style only (traits predicted from observed style alone, fitted on
training), B2 v1 z-flags accumulated over the same 5 sessions.

## Measures and gates (held-out players, after 5 SNGs; intervals by players, 95% bootstrap)
Gated traits = those with on average >= 10 trigger situations over 5 SNGs on dev (decided on dev before
held-out; the audit suggests sunk cost and chase will not qualify; they are reported, not gated).
- G1 ranking: per gated trait, AUROC of posterior mean vs truth; pooled AUROC beats B1 and B2 (CI of the
  difference above 0) and is at least 0.75.
- G2 calibration: posterior P(strength >= 0.3) calibrated within 0.10 (expected calibration error).
- G3 no invented traits: on twins, posterior P(trait) > 0.5 for at most 10% of player-trait pairs.
- G4 overlap: on the held-out confusable pairs, the false-presence rate of the partner trait is at most 15%.
Also reported, not gated: one-SNG results, recovery against number of hands, per-trait strength error.

## Frozen settings (chosen on dev; nothing below changes after this)
- Tables: results/trait_v2_tables.json, fitted on dev 87-89 (2,250 players: 900 mixed, 900 twins, 450
  competent), ridge 1.0, sha256 eea10cd191a7b6a4c63c48bd47ed2f6a6ef0ea6d24f8aad07cf935b4f94847aa.
- Posterior: prior P(absent) 2/3 (training prevalence), temper 0.5, mean-field 4 rounds, style-band cells need
  >= 20 training players (else the pooled cell).
- Tuning (dev 90, training population only): temper 1 / 0.5 / 0.3 x prior 2/3 / 0.8. Rule, stated after seeing
  the grid (disclosed): among settings with ECE <= 0.10 and twin false presence <= 0.10, the highest pooled
  AUROC, treating differences under 0.005 as ties and then preferring lower ECE. Temper 1.0 / prior 2/3 failed the
  twin rule (0.111). Chosen: temper 0.5, prior 2/3 (AUROC 0.871, ECE 0.036, twin 0.047; best 0.872).
- Gated traits (rule: >= 10 trigger situations per player over 5 SNGs on dev 90-91): ace_attachment (11-12),
  concealment (21-24), tilt (41-44), fear (37-41), overconfidence (136-151). Not gated, reported only:
  fit_or_fold (9.2-9.4), good_fold (9.2-9.8), chase (4.1-4.3), sunk_cost (1.3). Passed explicitly as --gated.
- G4 uses every confusable direction with >= 20 players; the gate is the largest false-presence rate.

## Dev check (dev 91, training population, frozen settings; results/trait_v2_dev_91.json)
After 5 SNGs: pooled AUROC v2 0.881, style-only 0.785, v1 0.602; v2 - style [+0.070, +0.125], v2 - v1
[+0.177, +0.229]; ECE 0.036; twin false presence 0.041; largest confusable false presence 0.08 (fit-or-fold ->
fear). After 1 SNG 0.737, after 3 0.839. Per trait (v2 / style / v1): ace 0.77/0.68/0.58, concealment
0.92/0.71/0.73, tilt 0.83/0.80/0.58, fear 0.83/0.65/0.59, overconfidence 0.97/0.93/0.88; ungated fit-or-fold 0.68,
chase 0.73, sunk cost 0.50, good fold 0.50 (no better than chance).

## Held-out run (one run, frozen code, needs the user's go)
Seed 9914, 150 groups (300 held-out mixed players + 300 twins + 150 competent), --heldout:
  collect --seed 9914 --groups 150 --heldout
  eval --temper 0.5 --gated ace_attachment concealment tilt fear overconfidence --reps 1000 --heldout
Pass = G1-G4 all hold. Fail = not accepted; no retuning on these seeds.
