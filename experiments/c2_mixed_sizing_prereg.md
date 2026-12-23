# C2: frozen confirmation of the two-size mixed sizing policy (pre-registration)

Status: FROZEN before any confirmation seed is used (user decision 21 Dec 22:06). Milestone: M2 (hard to
exploit), with the M1 payout contract as the non-inferiority gate. Wording: if it passes, `e1b_hu_mix` is the
best sizing candidate confirmed so far; it is NOT a better policy and is NOT promoted to the reference by this
result. The user decides any promotion.

## Why
Dev screen (dev 65/66, monitor 4630, `experiments/regimes_stacks_sizing_dev.md`): the only sizing policy that
kept payout level with the reference (+0.001 [-0.031, +0.032]) while removing most of the size reader's edge
(X1 cost 6.2 -> 0.7 bb per SNG), at a chip cost of -4.7 bb per SNG. One exploratory run; this confirms or
refutes it on fresh seeds.

## Frozen candidate
`e1b_hu_mix` = `poker.agents.l1_sizing.MixedSizingAgent` at the commit that freezes this file:
- identical to the reference `e1b_hu` except the size of a first post-flop bet the reference has decided to make
  with reason "value bet" or "bluff / continuation bet" and no bet to call;
- that size is all-in when SPR (min of own stack and the largest active opponent stack, over the pot) < 1.2,
  otherwise 0.5 x pot or 1.0 x pot with probability 0.5 each, drawn from its own generator
  (`Random(seed ^ 0x5A5A5A)`), independent of the hand; the reference's decisions and random stream are unchanged;
- no opponent reads, no thresholds besides SPR 1.2, no other parameters.
Comparator: the frozen reference `e1b_hu` (PR 24).

## Conditions (same as the reference's Level 1 evaluation)
- Fields: the nine Level 1 fields (`research/level1_fields.py`), `standard` SNG preset (1500 chips, 75 bb).
- Paired: same seed, deals, seatings and rotations for candidate and reference.
- Value run: `research/level1_gate.py --mode candidate --cand e1b_hu_mix --seed 9906 --blocks 600 --confirm`
  (600 blocks per field = the contract's confirmation size; block-level CIs).
- Exploitability run: `research/exploiter_sng.py --exploiters x1 x2 --seed 9907 --blocks 100 --confirm`, once
  with target `e1b_hu_mix` and once with target `e1b_hu` (reference, same seed, for context only).
- Seeds 9906 and 9907 are fresh (9900-9905 used). No other seed is used for this decision.

## Gates (all margins fixed here, before running)
G1 Payout non-inferiority (Level 1 contract margins):
  pooled payout difference (candidate - reference, block-level) lower 95% bound > -0.02 buy-ins, AND
  every field's payout difference lower 95% bound > -0.05 buy-ins.
G2 Exploitability:
  probe P1 (size -> hand class) passes on its bounds (contract: no size bin > 0.10 over the base rate, upper
  bound), AND the size reader X1's pooled cost to the candidate (block-level over the nine fields, paired
  against the `balanced` control) has upper 95% bound < 2.0 bb per SNG in chips AND < 0.02 buy-ins in payout.
G3 Chips: no pass/fail. The pooled and per-field chip differences are reported with CIs as a trade-off. Payout
  parity is not proof of equal playing strength.

Verdict: CONFIRMED (as best sizing candidate) iff G1 and G2 pass; otherwise NOT CONFIRMED. Applied by
`research/c2_confirm.py` exactly as written.

Reported, not gating: X2 cost to candidate and reference; probes P2 and P3 (P3 over-folding is a separate gate
the reference also fails; sizing is not expected to change it); the mix audit (share of half-pot among half-pot
and pot-size first bets, expected 0.45-0.55); stage report fields from the gate output.

## Rules
- No tuning after seeing any confirmation output. If a gate fails, the failure is diagnosed and any change is a
  new candidate with its own dev screen and its own fresh confirmation seed.
- The 77 call-off leak (stack-aware pre-flop) is not touched until this confirmation is reported.
- Runtime estimate: about 2 to 2.5 hours of cloud CPU (value run ~1.5-2 h, exploiter tables ~30 min).

## Amendment 1 (21 Dec 23:38, user's card choice; written before any exploiter output was read)
G2 additionally requires the size reader X1's pooled cost to the candidate in chips to have a POINT ESTIMATE
below 1.0 bb per SNG (user: "the size reader still gains less than 1 bb per SNG"), on top of the upper 95%
bound below 2.0 bb per SNG and below 0.02 buy-ins. Also reported: the chip cost per field (opponent type), to
see whether the deficit is concentrated. Everything else is unchanged. The exploiter run itself is unchanged.
