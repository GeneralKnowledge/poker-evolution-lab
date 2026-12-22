# Trait observer v2: frozen held-out result (seed 9914, 22 Dec, user go 13:23)

Pre-registration: experiments/trait_v2_prereg.md (frozen f66a5d6). One run, frozen code, tables and settings.
The only change after freezing: the collect step passed the seed-policy flag for confirmation seeds (it refused
to start); no method change. Outputs results/trait_v2_heldout_9914_collect.json, results/trait_v2_heldout_9914.json.
Held-out population: 300 mixed players on base styles never trained on (positional, adaptive), each holding one
of four confusable trait pairs never generated in training, + 300 twins + 150 competent players; 5 SNGs each.

## Gates (after 5 SNGs, gated traits ace attachment, concealment, tilt, fear, overconfidence)
| Gate | Result | Threshold | |
|---|---|---|---|
| G1 pooled AUROC | 0.892 (style only 0.693, v1 0.635) | >= 0.75 and beats both | PASS |
| G1 v2 - style only | [+0.177, +0.222] | CI above 0 | PASS |
| G1 v2 - v1 | [+0.221, +0.267] | CI above 0 | PASS |
| G2 calibration error | 0.068 | <= 0.10 | PASS |
| G3 twins read as traited | 4.3% | <= 10% | PASS |
| G4 largest confusable false presence (>= 20 players) | 7.8% (fear -> concealment) | <= 15% | PASS |

**Verdict: ACCEPTED as the milestone-3 trait observer, observer only.** Scope of the claim: it recovers the
simulator's trait mechanisms on unseen trait mixes and unseen base styles, ranked by posterior, after several
sessions. It is NOT evidence about human players or about traits whose mechanism differs from the generator's.

## Also reported (not gated)
- By sessions: AUROC 0.72 after 1 SNG, 0.85 after 3, 0.89 after 5 (style only 0.59 / 0.66 / 0.69).
- Per trait (v2 / style / v1): ace 0.77/0.52/0.58, concealment 0.93/0.65/0.67, tilt 0.89/0.79/0.61, fear
  0.87/0.65/0.62, overconfidence 0.96/0.92/0.82. Ungated: fit-or-fold 0.82, chase 0.62, sunk cost 0.50 and good
  fold 0.50 (chance; too little evidence, as the audit predicted).
- **Joint recovery at a 0.5 threshold is weak.** Players holding both traits of a pair, share read with both /
  one / neither above 0.5: concealment+fear 35/48/16%, fear+fit-or-fold 10/61/29%, tilt+ace 9/42/49%,
  overconfidence+sunk cost 0/84/16%. The observer ranks well and rarely invents traits, but at a decision
  threshold it usually commits to one trait of an overlapping pair and stays near the prior on the other. So
  "reliable" holds for ranking and false alarms, not yet for naming every trait a player has.

## Milestone record (user, 22 Dec 13:29)
Accepted as observer only. v2 ranks and calibrates evidence for the five gated traits after accumulated play; it
does NOT recover a player's complete trait profile and must not be described that way. Joint naming is a
documented limitation, not a failed gate (e.g. overconfidence + sunk cost: both named in none of the players
carrying that pair at 0.5). Carried forward to change detection: consume posterior evidence and uncertainty, never
a 0.5 label; a behaviour change may be reported without naming its cause; confounded explanations stay ambiguous.
