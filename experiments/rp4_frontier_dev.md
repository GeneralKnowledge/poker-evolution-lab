# RP4 (dev): exact exploitation-versus-exploitability frontier in heads-up push/fold

Diagnostic only. L1.1 is not changed and nothing is promoted. Exact computation on the cached equity matrix
(results/cfr/pushfold_equity_5000.json, solver poker/cfr/pushfold.py from branch claude/cfr-hu-pushfold, checked
there against Miltersen & Soerensen 2007). No seeds were used. Code: research/rp4_frontier.py,
research/rp4_agents.py, research/rp4_agent_points.py. Output: results/rp4/frontier_dev.json,
agents_dev.json, agent_points_dev.json.

## Set-up

- Opponents: the five Weak Player League profiles. Their big-blind calling range against an all-in is
  translated exactly (checked against the real agents in PokerKit heads-up spots: 100% agreement, beginner
  98% from sampling its mixture). As the button they open-raise 2.5x and never move all in, so "raise = push,
  limp = fold" is an abstraction on that seat.
- Exploiter: restricted Nash response at weights w = 0, .1, .25, .5, .75, .9, 1 (0 = equilibrium,
  1 = best response), CFR+ per seat, 1,500 iterations (equilibrium residual 1.3e-6 bb/hand).
- Chips: bb per hand averaged over the two seats, depths 5-20 bb. Payout: a heads-up match to the end at fixed
  blinds, T = 15 and 22 bb in play (the SNG's heads-up stage is 9,000 chips at 300/600 = 15 bb), equal stacks.
  P(win) is the payout (constant-sum stage: 1st minus 2nd = 1.2 buy-ins). Exact Markov chains and value
  iteration.

## 1. Chip frontier: small weights buy most of the edge for almost no risk

| Depth | Profile | w = 0.25 gain / expl | w = 0.5 | w = 0.9 | best response |
|---|---|---|---|---|---|
| 5 bb | fit-or-fold | +0.045 / 0.008 | +0.099 / 0.043 | +0.119 / 0.090 | +0.133 / 0.378 |
| 5 bb | station | +0.013 / 0.002 | +0.036 / 0.015 | +0.064 / 0.071 | +0.077 / 0.461 |
| 10 bb | fit-or-fold | +0.012 / 0.003 | +0.027 / 0.012 | +0.087 / 0.220 | +0.106 / 0.499 |
| 10 bb | station | +0.000 / 0.000 | +0.001 / 0.000 | +0.007 / 0.030 | +0.024 / 0.437 |
| 15 bb | lag | +0.004 / 0.001 | +0.007 / 0.003 | +0.016 / 0.032 | +0.018 / 0.092 |

(Full table in the JSON: all 5 profiles x 6 depths x 7 weights.) The last step to the best response usually
multiplies exploitability by 4-15 for the last 10-25% of the gain. At 10 bb the station's calling range is
almost the equilibrium's, so there is almost nothing to take.

Wrong model (10 bb): a strategy built at w = 0.5 for one profile never loses more than 0.002 bb/hand against
another. A best response built for passive or fit-or-fold loses 0.012-0.023 against station or lag.

## 2. Payout is a different target from chips

| T | Profile | equilibrium P(win) | payout best response | its own worst case | chip best response in payout | chip w = 0.5 in payout |
|---|---|---|---|---|---|---|
| 15 | station | 0.679 | +0.086 | 0.009 | -0.004 | -0.006 |
| 15 | passive | 0.719 | +0.061 | 0.021 | +0.022 | +0.002 |
| 15 | lag | 0.557 | +0.048 | 0.400 | +0.037 | +0.015 |
| 15 | fit-or-fold | 0.715 | +0.066 | 0.081 | +0.054 | +0.017 |
| 15 | beginner | 0.647 | +0.058 | 0.181 | +0.041 | +0.014 |
| 22 | station | 0.621 | +0.109 | 0.009 | +0.009 | -0.002 |

- The equilibrium alone already wins 53-72% of matches against every profile.
- Chip-optimal exploitation is the wrong objective against the station and the passive player: the chip best
  response barely moves P(win), and chip RNR lowers it slightly, while a payout best response adds +0.06 to
  +0.11 P(win) (+0.07 to +0.13 buy-ins per heads-up match). The edge against them is in how the stacks
  evolve over the match, not in single-hand chips.
- Payout best responses are extremely brittle: their own worst case is P(win) 0.009-0.08 against station,
  passive and fit-or-fold (equilibrium: 0.500).
- The equilibrium's own payout worst case is 0.500, so the chip equilibrium is also safe in payout here.

## 3. Frozen agents in the same game (fresh agents, priors only, 3 seeds per class)

| Agent | Button, 10 bb | Big-blind call share, 10 bb (eq 0.37) | Big-blind exploitability, 10 bb |
|---|---|---|---|
| L1.1 | never all in: min-raises 73%, at every depth 5-20 bb | 0.46 | 0.034 |
| L1.0 | the same | 0.11 | 0.588 |
| ICM0 | pushes 52% (eq 58%), button expl 0.024 | 0.50 | 0.079 |
| T1-icm | pushes 100% up to 12 bb, button expl 0.333 | 0.70 | 0.240 |
| T1-payout | pushes 100% up to 12 bb, button expl 0.333 | 0.55 | 0.102 |

- L1.1 does not play push/fold heads-up at any depth from 5 to 20 bb. Its button never moves all in, so
  its button play can't be placed on this frontier, and the abstraction does not hold for that seat.
- L1.1's big-blind call range is close to the equilibrium's (exploitable by 0.02-0.05 bb/hand). Against
  T1's any-two shove it does better than equilibrium calling (+0.06 to +0.11 bb/hand), so T1-icm's edge
  over L1.1 is not L1.1 folding too much to shoves.
- T1-icm and T1-payout are far from equilibrium (any two at <= 12 bb, wide calls) and exploitable by
  0.1-0.44 bb/hand in this game. Their B result therefore comes from exploiting the roster, not from playing
  near equilibrium. The attribution diagnostic should check whether L1.1's heads-up min-raise button is where
  T1-icm earns.

## What this gives A and C

- A useful exploitation boundary for A: against Weak League profiles, w around 0.25-0.5 captures 30-75% of
  the chip edge at <= 0.04 bb/hand of exploitability. Anything that scores much above that band is taking
  risk, and in payout terms near-best responses can be beaten almost every match.
- For C: chip-EV and payout disagree most against the station and the passive player. These two are the
  first places to look for chip-EV/ICM disagreements in full SNGs.

## Limits

Heads-up push/fold only. Fixed blinds in the match. Weak League button seat is abstracted. Agents are read at
their priors with no opponent history. The payout frontier between equilibrium and the payout best response
(payout RNR) is not computed yet.
