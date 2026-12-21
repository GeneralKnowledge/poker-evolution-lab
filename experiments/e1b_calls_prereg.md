# E1-B post-flop calling diagnostic (pre-registration)

Frozen 2026-12-21 before seeds 475-478 were used. Motivation: results/disagree_report.md (PR 16):
at competent tables both references fold where E1-A calls post-flop (exploratory split, +18..+22 bb/spot).
E1-A stays frozen as the control; only the post-flop call threshold changes in the arms
(`poker/agents/e1b.py`, spec `e1b:<mode>,<delta>`).

## Arms
- **C (primary)** `e1b:conf,0.4`: call margin + 0.4 x w, w = E1-A's confidence in the bettor's
  went-to-showdown rate x clip((0.55 - wtsd)/0.20, 0, 1). Weak/loose bettors give w ~ 0.
- **U (comparator)** `e1b:uniform,0.4`: call margin + 0.4 everywhere ("just tighter").
- Control: E1-A (`mathematical`), unchanged.

delta = 0.4 chosen on monitor seeds 4510/4511 (exploratory, results/e1b_screen*_4510_4511.json):
conf 0.1/0.2/0.3/0.4/0.5 competent +8/+32/+51/+60/+56, weak ~0; uniform 0.1/0.2/0.3 competent
+24/+48/+62, weak -2/-14/-36 bb/100. Middle of the conf plateau; U uses the same delta.

## Data
`research/e1b_calls.py --seeds 475 476 477 478 --decks 400`, five tables (soft, styles, adversarial,
5xE1-A, mixed), arm in slot 0 vs the same lineup with E1-A in slot 0, same decks and seat rotations,
all-in-adjusted bb/100. Competent = styles + 5xE1-A; weak = soft + adversarial + mixed.

## Decision rule (per arm)
"Reduces the competent-table leak without sacrificing the weak-table edge" is CONFIRMED only if all:
1. competent pooled (arm - E1-A) lower 95% bound > 0;
2. weak pooled lower 95% bound > -10 bb/100 (non-inferiority);
3. no table with a Holm-significant loss (5 tables, two-sided 0.05).
Otherwise NOT DEMONSTRATED (or "tighter everywhere" if 1 passes and 2 fails). No retuning after
seeing 475-478. Chip EV only; SNG/tournament value not measured (SNG env lives in PR 2).
