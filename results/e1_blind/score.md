# E1 blind diagnosis: score (EXPLORATORY, dev seeds 438/439, Bonsai-9B Q2_0)

Prereg `experiments/e1_blind_diagnosis_prereg.md` (2dad1b8 + amendment a0a91c5). LLM answers frozen by the laptop
run (a0a91c5, ~26 min) before the ground truth was opened. Ground truth: poker lab thread,
`results/ground_truth_e1.json` on claude/sanity-checker e7b2172 (seeds 434/435, decision-quality classes).
Raw LLM output: laptop `~/pel-thought/results/e1_blind/llm_20261220T1751Z.json` (not pushed).

Truth (mapped): Agent X = PPO s48 -> overfold -> **folds_too_much**; Agent Y = E1-A -> range_overestimate ->
**calls_too_much**.

| Sample | LLM top-1 X (PPO) | LLM top-1 Y (E1-A) | Baseline top-1 X | Baseline top-1 Y |
|---|---|---|---|---|
| S1 | folds_too_much ✓ | folds_too_much ✗ | bluffs_into_callers ✗ | oversized_value ✗ |
| S2 | folds_too_much ✓ | folds_too_much ✗ | oversized_value ✗ | calls_too_much ✓ |
| S3 | folds_too_much ✓ | folds_too_much ✗ | bluffs_into_callers ✗ | calls_too_much ✓ |

- Primary (both agents right in >= 2 of 3 samples): **fail** (PPO 3/3, E1-A 0/3).
- LLM hits 3/6 vs baseline 2/6: beats the baseline, but the primary condition fails.
- **Verdict: NOT DEMONSTRATED.**
- Secondary: truth in top 3: PPO 3/3, E1-A 2/3. Different top-1 for the two agents: 0/3. PPO table tie: not
  applicable (ground truth finds PPO's bluffs net positive on every table).
- Why: the model gave the same top-1 to both agents in every sample, and 4 of 6 top-3 lists repeat the category list's
  own order (folds_too_much is the third listed but the first "real" error class it reaches for; S2 Y lists it three
  times; S3 X invents "missing"). Its PPO hit therefore looks like anchoring, not discrimination. Format failures:
  "tables" mapped tables to themselves in 4 of 6 answers.
- Note: under decision-quality classes, PPO s48's main leak is overfolding, not the opponent-dependent bluffing PR 8
  saw in hindsight.
