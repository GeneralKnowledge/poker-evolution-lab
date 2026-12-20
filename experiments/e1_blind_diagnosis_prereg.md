# Experiment E1: blind diagnosis (pre-registration, frozen before any LLM output is seen)

Question: can an LLM that reads an agent's decision records, without any results, name the same main weakness as
our independently measured loss classification? Or is it only a convincing storyteller?

Status: EXPLORATORY (dev seeds). Designer's note: the designer has read PR 8's loss classification. To limit leakage,
the taxonomy below uses the same plain categories for both agents, includes categories that are not expected to
win, and no prompt is changed after any LLM output has been seen.

## Subjects and data
- E1-A (`mathematical`) and PPO s48 (`neural:training/checkpoints/ppo_s48.npz`), shown to the LLM as "Agent X" and
  "Agent Y" (assignment fixed by `random.Random(438)`, stored in `results/e1_blind/key.json`, never in a prompt).
- Tables soft, styles, adversarial, 5xE1-A (PR 8's lineups), shown as T1-T4 in a fixed shuffled order (key file).
- Fresh dev seeds 438 and 439, 40 decks x 6 rotations per table and seed.
- Cases: thought records with everything after the decision removed (no review, no outcome, no shown cards, no
  expectation checks), no agent name, kind or parameters. Only decisions that put chips at risk or give them up:
  facing a bet (fold/call/raise), or betting/raising post-flop. Three disjoint samples (S1-S3) of 30 cases per
  agent per table (120 per agent per sample), drawn with `random.Random(4380 + sample)`.

## Taxonomy given to the LLM
| id | definition | ground-truth classes mapped to it |
|---|---|---|
| calls_too_much | calls bets without enough real equity (including over-rating its hand or reading opponents' ranges too wide) | call_error, range_estimate |
| bluffs_into_callers | bets or raises weak hands against opponents likely to call | bluff_called |
| folds_too_much | folds hands that had enough equity to continue | fold_error |
| oversized_value | bets strong hands so large that weaker hands fold | value_folded |
| misreads_opponent | acts on an opponent statistic that does not fit that opponent | opponent_model |
| passive_with_strength | checks or calls strong hands that should bet or raise | (none; decoy) |
| none | no clear weakness | - |

Classes added by PR 9/11 ground truth are mapped to these ids before the run; unmappable ones count as misses.

## Procedure (`research/e1_blind/diagnose.py`, laptop Bonsai-9B, temperature 0, thinking off)
1. Map: batches of 6 cases; per case the model returns a category id (or none) and one line citing record fields.
2. Reduce: per agent and sample, the counts per category per table plus up to 20 of its one-line reasons go to a final
   call that returns a ranked top 3 with the tables where each applies.

## Non-LLM baseline (same cases)
Per agent, a proxy rate for each category relative to the other agent: calls facing a bet / decisions facing a bet;
bets or raises with equity (own estimate, else equity vs random) < 0.35; folds facing a bet with equity >= price;
all-in or >1.5x-pot raises with equity > 0.7. Top-1 = the category with the largest ratio to the other agent.

## Scoring (against the poker lab thread's `results/ground_truth_e1.json`, main weakness per agent)
- Primary: top-1 category equals the mapped ground-truth main weakness, for both agents, in at least 2 of 3 samples.
- Must also beat the baseline: LLM primary hits (0-6 over agents x samples) > baseline hits.
- Secondary (reported, not pass conditions): truth in top 3; the two agents get different top-1s; for PPO s48, does
  the LLM tie its bluffing weakness to the competent tables (styles, 5xE1-A) rather than the weak ones.
- Verdict: "demonstrated" only if primary and baseline conditions hold; otherwise "not demonstrated". Exploratory
  either way (dev seeds, one model).

## Amendment 1 (before any LLM run; ground-truth file not opened)

The poker lab thread's ground truth (`results/ground_truth_e1.json`, branch claude/sanity-checker, e7b2172) uses
decision-quality classes judged with a reference estimator (dev seeds 434/435), not PR 8's hindsight flags, and covers
the soft, styles and adversarial tables. Mapping, fixed now from the class names alone:
range_overestimate -> calls_too_much; overcall -> calls_too_much; overfold -> folds_too_much;
losing_bluffs -> bluffs_into_callers. Any other class counts as a miss. The 5xE1-A cases (T1) stay in the samples
(they were drawn before this amendment) but no score depends on T1; the PPO s48 table-tie check uses styles (T2)
as the competent table. Seed 438 was also the poker lab's E1-A calibration check seed; it is not a ground-truth
seed, so the overlap does not touch the scoring.
