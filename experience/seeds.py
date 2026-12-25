"""Seed ranges. Every seed belongs to exactly one purpose; evaluation seeds never become training data.

Seeds 1000-2999 were used before M3 for E1-A tuning (1000-1002), C0 recording (1100, 1101), PPO
in-training evaluation (2000 + iteration), PPO confirmation (1201, 1202) and the M3 gates (1200, 1300).
They are frozen as "legacy": no new run may use them, so nothing evaluated there can leak into training.
"""
from __future__ import annotations

SEED_RANGES = {
    "dev": (1, 449),          # development evaluation (gates, leaderboards)
    "confirm": (450, 499),    # reserved: pre-registered confirmations only; see CONFIRM_SEEDS_USED
    "heldout": (500, 999),    # protected benchmark
    "legacy": (1000, 2999),   # burned before M3; refused for new runs
    "monitor": (3000, 9899),  # in-training progress evaluation (never training data, never a gate)
    "confirm2": (9900, 9999),  # second confirmation block (added 2026-12-21 when 450-499 ran out); purpose "confirm"
    "train": (10000, 2**31 - 1),
}
# Held-out seeds already looked at (selection on them is spent): promotion must use fresh ones.
HELDOUT_SEEDS_USED = {500: "M2 leaderboard", 501: "M2 leaderboard", 502: "M2 leaderboard (challenger picked)",
                      503: "challenger confirmation", 504: "challenger confirmation",
                      505: "challenger confirmation", 506: "PPO it115 held-out check", 507: "PPO s48 (feature-aligned) held-out check", 508: "PPO s48 held-out confirmation", 509: "PPO s48 held-out confirmation"}


def purpose_of_seed(seed: int) -> str:
    for p, (lo, hi) in SEED_RANGES.items():
        if lo <= seed <= hi:
            return "confirm" if p == "confirm2" else p
    raise ValueError(f"seed {seed} is outside every range")


# Confirmation seeds already used (each by a run pre-registered in results/*prereg*.json). Never reuse.
CONFIRM_SEEDS_USED = {**{s: "router fallback confirmation" for s in [*range(450, 455), *range(470, 475)]},
                      **{s: "PPO s48 vs router comparison" for s in [*range(460, 465), *range(480, 485)]},
                      # Other confirmation runs on parallel branches (PRs 3, 6, 7, 12-14) also used 455-459,
                      # 465-467, 485-497. Decision disagreement analysis (experiments/disagree_prereg.md):
                      468: "decision disagreement analysis", 469: "decision disagreement analysis",
                      **{s: "E1-B post-flop calling diagnostic" for s in range(475, 479)},
                      498: "E1-B attack test", 499: "E1-B attack test",
                      479: "E2-A cold start (SNG)",
                      9900: "E2-B identification", 9901: "E2-B identification", 9904: "Level 1 step 2A gate",
                      9902: "E1-C (spent: stopped after rule amendment)", 9903: "E1-C confirmation (amendment 1)",
                      9920: "RP1 variance-reduction confirmation (cross-play + gate pair)",
                      9921: "Instrument B frozen cross-play ranking, roster v1 (benchmark seed)",
                      9970: "W4 fair information oracle replication (experiments/w4_replication_prereg.md)"}
