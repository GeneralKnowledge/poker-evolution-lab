# Change detection audit (milestone 4, before v2), dev seeds 92 (context fit) and 93 (analysis), exploratory

`research/change_audit.py`, `results/change_audit_93.json`. 250 groups per seed; a group = two controlled
changers, each with a stationary twin (same start, never changes), one stationary tilt-prone player (tilt 0.6,
fear 0.5) and one competent player, playing 5 standard SNGs together (players and their histories persist).
Changes (drawn per changer, onset at the player's hand 30 / 80 / 150 / 250): big style shift (tight <->
aggressive), small style shift (tight <-> positional, bluffer <-> adaptive), a trait switched on (0.6,
persistent), a temporary 30-hand big style episode, a 120-hand gradual drift. A detection counts within 60 hands
after the change; the same hand window on the matched twin gives the chance rate of that detector.

Found on the way: the switches do change play (pooled VPIP tight -> aggressive 0.27 -> 0.41), but a standard SNG
gives a player only 45 hands, so a 60-hand window holds about 35 pre-flop decisions.

## 1-2. What can be detected (within 60 hands; detected / matched-twin chance)
| Detector | all changes | big style | small style | trait on | temporary | drift | stationary alarms per 100 hands |
|---|---|---|---|---|---|---|---|
| D1 existing, z 3 (default) | 0.21 / 0.15 | 0.33 / 0.22 | 0.15 / 0.13 | 0.14 / 0.09 | 0.17 / 0.15 | 0.20 / 0.15 | 0.22 |
| D1, z 2.5 | 0.48 / 0.32 | 0.59 / 0.37 | 0.44 / 0.33 | 0.39 / 0.28 | 0.43 / 0.31 | 0.53 / 0.30 | 0.68 |
| D2 context-conditioned, z 3 | 0.15 / 0.12 | 0.24 / 0.14 | 0.06 / 0.13 | 0.17 / 0.03 | 0.15 / 0.15 | 0.11 / 0.14 | 0.16 |
| D3 full information (ceiling), z 3 | 0.17 / 0.13 | 0.29 / 0.14 | 0.06 / 0.14 | 0.14 / 0.06 | 0.20 / 0.14 | 0.15 / 0.15 | 0.18 |
Every detector at every threshold sits only a little above its own chance rate; lowering the threshold raises
both together. The old test's "5 of 142 caught" is the same picture.

**Ceiling, change point KNOWN** (after vs before significant on any stat; changer / twin at the same hand):
big style shift 0.37 / 0.15 after 30 hands, 0.38 / 0.30 after 60, 0.41 / 0.24 after 120 (public); with own
cards 0.31 / 0.06, 0.28 / 0.08, 0.35 / 0.09. Small shifts, trait onsets and drift are at or near chance even
then. So even an observer told WHEN the player changed cannot confirm a tight <-> aggressive switch for most
players within 120 hands; no online detector can beat that.

## 3. What creates false alarms
- **Tournament stage read as change.** D1 alarms on stationary twins 0.14-0.17 per 100 hands early, 0.40-0.46
  late and heads-up (about 3x). Conditioning on context (D2) flattens this to 0.11-0.25 but loses detection in
  proportion: no net gain at matched false alarms.
- **Card luck.** In the known-change-point test the twin's chance rate is 0.15-0.30 from public actions but
  0.05-0.09 once each decision is judged against the hand actually held: much of the apparent "change" in a
  stationary player is simply the cards they were dealt.
- 9% of stationary player-SNGs get at least one D1 alarm at the default (25% at z 2.5).

## 4. How much evidence
45 hands per player per SNG. Within one SNG only big shifts are above chance at all; multi-SNG accumulation helps
only for persistent changes (onset 150: D1 0.27 vs onset 30: 0.18), and few changers have 120+ hands after
their change inside 5 SNGs. Temporary states: the tilt-prone player's alarm rate is barely higher inside its
loss windows (0.18 vs 0.14 per 100 hands): episodes of tilt are essentially invisible to these detectors.

## 5. Which evidence does the work
Showdown-assisted evidence adds nothing (D2s = D2 to the third decimal): too few shown hands. Own cards (a
ceiling) mainly remove card-luck noise rather than add detections.

## What this means for a v2
1. Judge detection as EXCESS over the matched stationary twin at a FIXED false-alarm rate (an ROC point), never
   raw detection: raw rates here are mostly chance.
2. The evidence ceiling decides what "meaningful" can be: only large changes (big style shifts and their
   temporary episodes, possibly onsets of the high-evidence traits) are detectable at all in this format.
   Small shifts and drift should be reported, not gated.
3. The two removable noise sources are stage/context and card luck. Card luck can only be reduced with
   card-free models of expected action (the trait v2 likelihood tables condition on style and context) or with
   showdowns, which are too rare. A change score should come from the existing posterior machinery (evidence
   and uncertainty, per the user's 13:29 note), not from a new z-test.
