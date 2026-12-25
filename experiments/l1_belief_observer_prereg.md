# Level 1 belief-observer validation (pre-registration)

Status: FROZEN at the commit that adds this file, before seed 9931 is used. User review 2026-12-25 10:30Z: after X3
failed, separate the inference problem from the decision problem; validate the belief as a read-only observer on our
own tournament opponents, held out by tournament seed, before any new strategy. No decision changes, no candidate.

## Tool and arms

`research/external/belief_l1_observer.py` (this commit). L1.1 (`e1b_hu_sc`) plays the 9 Level 1 fields unchanged;
arms only observe; hidden cards come from the simulator history for scoring only.
- A0 L1.1 scalar range (its width and post-flop keep, exact density, 5% floor)
- A1 hand-level prior without updates (L1.1's preflop width as 1,326 weights)
- A3 the generic potential-aware belief exactly as in X3 (online per-opponent rates shrunk to continue .50 / raise .08)
- A3p diagnostic: A3 with the shrinkage centre set to pooled Level 1 response rates by street and size bucket,
  fitted on dev seed 424 (`results/external/l1obs/pooled_rates_424.json`), frozen here

Rows: D = L1.1's post-flop decisions x live opponents (log loss of the true holding, PIT); R = every opponent
response to a post-flop bet (action log loss for the true hand, calibration of P(continue)); E = L1.1's post-flop
bets, one opponent, that the opponent continued (predicted equity vs equity against the true hand).

## Dev (seed 424, 20 blocks, results/external/l1obs/dev_424.json) - looked at before freezing

After 1 call A3 - A0 = +0.20 [+0.17, +0.24] nats, after 2+ calls +0.79 [+0.65, +0.93] (worse); after a raise -0.53
(better). A3 predicts weak hands continue 0.14-0.24 of the time; actual 0.69-1.00 for stations, beginners,
baitswitch, lag, random, but 0.02 for fit-or-fold and value profiles. River equity vs continuing hands: actual 0.78,
A0 0.71, A3 0.45. A3p halves the harm (+0.07 / +0.26) but is still worse than A0 after calls.

## Held-out run (fresh seed 9931; nothing tuned after this commit)

    PYTHONPATH=. python research/external/belief_l1_observer.py --seed 9931 --blocks 100 --confirm \
        --pooled results/external/l1obs/pooled_rates_424.json --out results/external/l1obs/heldout_9931.json

Intervals: 95% over (field, tournament block), as in the tool.

## Questions and decision rules (set from dev, tested once on 9931)

H1 Likelihood does not transfer after calls: A3 - A0 log loss, rows with >= 1 call and no raise, lower bound > 0.
H2 Raises do carry information: A3 - A0 after a raise, upper bound < 0.
H3 Continuing-range equity: on the river, A3_cont bias (predicted - actual) is below A0's bias, and A3_cont's
   absolute bias is larger than A0's.
H4 Wide callers: for weak true hands, A3's mean predicted P(continue) is at least 0.30 below the actual continue rate
   for each of weak:station, weak:beginner, station, baitswitch.
H5 (diagnostic) A3p - A0 after calls, lower bound > 0 = pooled rates alone do not rescue the likelihood.

Reading: H1 true = the likelihood model itself does not transfer (the X3 loss needs no decision-valuation story);
H1 false = the problem is more likely the decision valuation (check continuation, future betting, raises).
Everything else is reported by field, opponent program, street, position and size bucket, without pass marks.
Seeds 9932-9934 stay unused.
