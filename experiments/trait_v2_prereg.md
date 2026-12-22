# Trait observer v2: pre-registration DRAFT (milestone 3; not frozen until the user picks how it is judged)

Exit condition (user, 22 Dec 11:10): recovers overlapping tendencies reliably. Audit: experiments/trait_audit.md.
Assumes the recommended option on the 13:1x card: judged over several sessions per player.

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
situations; the probability of a hand being shown is modelled from the public line so shown hands are not
treated as a random sample. Tables fitted on training seeds only, from public data plus truth labels.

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

## Seeds
Fitting dev 87-89, tuning dev 90-91, held-out confirmation 9914 (next free), one run, frozen code.
