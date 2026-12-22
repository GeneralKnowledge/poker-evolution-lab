# Alien track, dev round 2: behaviour as a language (H-A)

**Status: exploratory (dev).** Same discovery records and fit/check split as round 1
(`experiments/alien_dev1_results.md`); nothing confirmed, no agent changed, no seeds used.
Code `research/alien/language.py` (+ `language_ablation.py`), results `results/alien/ax3/`. Runtime about 4 minutes.

Question (user's H-A): does the grammar of a player's actions predict their next action, or their hidden
strength, beyond ordinary poker variables?

Four nested feature sets, one multinomial logistic model each, scored on check tournaments (log loss per
decision, gain vs situation-only, 95% interval over tournament blocks):
S situation (street, facing a bet, price, players, position, depth band, stage, raises); SH + running player
statistics (VPIP, PFR, post-flop aggression, fold to a post-flop bet, hands seen: the kind of input L1.1's own
model has); SG + grammar (this hand's own line, last street's action, last aggressor and its size, number of
aggressions, how the previous hand ended); SHG both.

## Results

| Target | Stats add (SH - S) | Grammar adds beyond stats (SHG - SH) |
|---|---|---|
| Next action, 936K opponent decisions | +0.0026 [+0.0020, +0.0031] | **+0.0228 [+0.0215, +0.0242]**, positive in all 8 populations (+0.018 to +0.028) |
| ... pre-flop facing a raise | +0.003 | +0.008 |
| ... post-flop, unopened | +0.003 | +0.038 |
| ... post-flop, facing a bet | 0.000 | **+0.078 [+0.070, +0.087]** |
| Hidden strength when they bet or raise (action and size given to all sets), 211K | +0.0061 [+0.0045, +0.0076] (pre-flop) | **-0.0005 [-0.0015, +0.0005]**: nothing |

## Challenge: what carries the gain

Post-flop ablation (`results/alien/ax3/ax3_ablation.txt`): the gain is almost all the player's **own line**
(their last few actions: +0.038 alone of the +0.045) and **what they did on the previous street** (+0.026
alone). Last aggressor and its size add +0.005; the previous hand's ending adds nothing (-0.0005).

So the "grammar" is mostly **initiative and line**: whether this player bet the last street, check-called,
check-raised. Those are conventional poker variables (continuation-bet and check-raise frequencies); they were
missing from the situation set, not alien. The genuinely unconventional parts (size relations, the previous
hand) add nothing measurable here.

## What it means

- **H-A, next action: supported (dev), but not alien.** A player's line predicts their next action far better
  than their running statistics do (about 9x here). That matters because L1.1's own fold prediction has no skill
  over a constant base rate (PUB U5, seed 9943), and L1.1's model reads this hand's raises and calls but not
  the order. A line-aware fold predictor is a concrete, conventional lead for the main lab.
- **H-A, hidden strength: not supported.** Once the action and its size are known, the sequence adds nothing
  about cards. The line predicts what a player *does*, not what they *hold*: it describes their decision rule's
  state (H-E, decision physics), not their range. This is a useful negative: the PUB oracle gap is about cards,
  and grammar won't close it.
- Population caveat: these opponents are programs whose rules key on exactly such lines; humans may differ.

## Not done (held)

The benchmark reader arm. HIIT asks for the opponent's next action at L1.1's decision, before L1.1 acts, so the
reader must average over L1.1's possible actions; that is a decision-chain model (H-DC), not a drop-in. Worth
building only if the main lab wants a line-aware fold predictor; offered, not started.
