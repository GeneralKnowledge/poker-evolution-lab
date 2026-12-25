# Level 1 belief-observer validation: result (held-out seed 9931)

Prereg `experiments/l1_belief_observer_prereg.md` (frozen c7f515a). Run as frozen: seed 9931, 100 blocks x 9 Level 1
fields x 6 rotations, L1.1 playing, arms observing. Output `results/external/l1obs/heldout_9931.json`. 192,538
decision rows, 155,894 responses, 31,331 continued bets. Seed 9931 is spent; 9932-9934 unused.

## Verdict: the generic likelihood does NOT transfer to our tournament opponents (H1 true)

| | Result | Rule |
|---|---|---|
| H1 after calls, A3 - A0 log loss | 1 call +0.216 [+0.201, +0.231]; 2+ calls +0.767 [+0.708, +0.827] nats | true (both bounds > 0) |
| H2 after a raise, A3 - A0 | -0.547 [-0.583, -0.510] | true |
| H3 river equity bias vs continuing hands | A3_cont -0.284 [-0.301, -0.267]; A0 -0.028 [-0.043, -0.013] | true |
| H4 weak hands' P(continue), A3 vs actual | weak:station .19 vs .75; weak:beginner .20 vs .69; station .14 vs 1.00; baitswitch .14 vs 1.00 | true (all gaps > .30) |
| H5 pooled rates (A3p) - A0 after calls | 1 call +0.079 [+0.068, +0.089]; 2+ +0.232 [+0.188, +0.276] | true |

Log loss of the true holding (nats; uniform ~7.1) by what the opponent did this hand:

| State | n | A0 L1.1 | A1 prior | A3 generic | A3p pooled rates |
|---|---|---|---|---|---|
| no response to a bet | 160,242 | 7.043 | 7.040 | 7.040 | 7.040 |
| 1 call | 22,746 | 6.948 | 6.935 | 7.159 | 7.022 |
| 2+ calls | 4,369 | 7.119 | 7.061 | 7.875 | 7.332 |
| raised | 5,181 | 6.785 | 6.797 | 6.264 | 6.243 |

## What it shows

- Calls in Level 1 fields say little about strength, and how little depends on the player. With a weak true hand,
  stations, beginners, baitswitch and random continue 69-100% of the time; fit-or-fold and value profiles 1-2%. A
  single strength-monotone likelihood, matched only to the overall continue rate, removes the weak hands that stations
  keep. Against Slumbot (balanced) the same likelihood helped by -0.39 nats.
- The response rates are also wrong at the start of every tournament: the shrinkage centre .50 is far below the
  field's real continue rate (~.70-.77), so the threshold sits too high. Pooled field rates halve the harm but do not
  remove it: the problem is the shape of the likelihood across players, not only the rate.
- Raises do carry information for every field (-0.55 nats).
- L1.1's own range after calls is nearly calibrated here (river equity bias -0.03), and the prior alone is slightly
  better than L1.1's keep rule after calls (-0.015 / -0.056): in these fields L1.1 narrows a little too much, the
  opposite of its Slumbot problem (+0.30 overshoot). Which way narrowing should go depends on the opponent.
- Fit-or-fold is the exception: L1.1 overstates its equity when called (0.59 vs actual 0.46) and A3's continuing range
  is right (0.45). That matches X3's only gain (fitfold +0.024 payout).

## Reading for X3

The X3 loss needs no decision-valuation story: the belief itself was wrong about who calls with what, most of all
against wide callers, exactly where X3 lost chips. The two decision-rule shortcuts (no out-of-position check
continuation, raises not valued) remain real but are not needed to explain the result.

Post hoc, untested: a usable observer would need the hand-strength dependence of calling to be per player (e.g. a
mixture over "calls with anything" / "calls with strength" styles, learned online with a population prior), checked
the same read-only way before any decision uses it.
