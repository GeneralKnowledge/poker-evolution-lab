# P1: frozen confirmation of the opponent-conditioned post-flop shove range (pre-registration)

Status: FROZEN before any confirmation seed is used (user card, 23 Dec 08:51: "Price-guarded, gate on real
exploiters"). Programme priority 2 (opponent-conditioned range model). Parent: frozen L1.1 `e1b_hu_sc`
(fingerprint in tests/test_reference.py), which stays the reference whatever the result. A pass makes the candidate
a confirmed candidate; promotion is the user's decision.

## Frozen candidate
`e1b_hu_ar:0.4` = `poker.agents.l1_allinrange.AllinRangeAgent(min_size=0.4)` with the table
`poker/agents/data/p1_shover_keep_v0.json` (fitted on dev 101-102 only), at the commit that freezes this file.
Identical to L1.1 except: post-flop, facing an all-in (the street's last raiser is all in), when the call costs at
least 0.4 of the pot before it, the shover's board keep is multiplied by the table's factor for the public context
cell (street; bet / raise / check-raise; shover's aggression in L1.1's own public model; shove size vs pot; stage;
backing off to coarser cells). L1.1's calling rule and margins are unchanged. Dev evidence:
`experiments/p1_allin_ranges_dev.md` (dev 101-108).

## Runs (fresh confirmation seeds; nothing else is used for the verdict)
1. `level1_gate.py --mode candidate --cand e1b_hu_ar:0.4 --seed 9916 --blocks 600 --confirm` (9 Level 1 fields,
   paired deals / seatings / rotations, block CIs, slices, probes) -> results/p1/confirm_9916.json
2. Unfamiliar layer (reported only): `--fieldset m5_heldout --seed 9917 --blocks 300 --confirm`
   (FIELDS_M5_HELDOUT; never used in fitting or dev) -> results/p1/confirm_9917_m5h.json
3. Exploiters: `exploiter_sng.py --seed 9918 --blocks 200 --confirm --keep-blocks` for the candidate and for L1.1,
   same seed and deals -> results/p1/confirm_9918_expl_{cand,ref}.json
4. Range only: `p1_allin_ranges.py collect --seed 9919 --blocks 40 --confirm` (11 fit populations), then
   `eval --table poker/agents/data/p1_shover_keep_v0.json` -> results/p1/confirm_9919_range.json

## Gates (fixed here; applied by research/p1_confirm.py exactly as written)
G1  Non-inferiority (Level 1 contract): pooled payout (cand - L1.1) lower 95% bound > -0.02 buy-ins AND every
    field's lower bound > -0.05.
G1b Improvement: pooled payout lower 95% bound > 0.
G2  Range (tested before the decision claim): on 9919, corrected mean equity bias |bias| <= 0.03 AND the MSE
    change (corrected - L1.1) has upper 95% bound < 0.
G3  Exploitability (replaces the probe as a gate, per the user's choice): for each exploiter x1, x2, x3, the
    candidate's extra cost over L1.1's, paired by block on 9918, has upper 95% bound <= 0.02 buy-ins.
Reported, no pass mark: pooled and per-field chips; probes P1-P3 vs L1.1 (P3 expected to show more folding to
pot-size shoves); powered slices; payout and chips by stage / depth; unfamiliar fields (run 2); compute per decision.
Verdict: CONFIRMED (improvement) iff G1, G1b, G2, G3; NON-INFERIOR ONLY iff G1, G2, G3 but not G1b; else NOT
CONFIRMED.

## Rules
No tuning after any confirmation output; a failure is diagnosed and any change is a new candidate with new dev
screens and fresh seeds. Seeds 9916-9919 are spent once run starts. Runtime about 3 hours of cloud CPU from a
frozen worktree at the freezing commit.
