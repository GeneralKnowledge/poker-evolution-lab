"""The nine Level 1 evaluation fields (frozen with the Level 1 contract, 21 December 2026).

Slot 0 is the candidate; these five fill the other seats. Same fields as every Level 1 report since E1-C.
"""
FIELDS = {
    "soft": ["random", "station", "tight", "aggressive", "balanced"],
    "competent": ["style:tight", "style:aggressive", "style:bluffer", "style:positional", "style:adaptive"],
    "deceptive": ["profile:value", "profile:bluffer", "profile:switch", "baitswitch", "showbluffer"],
    # Weak Player League (poker/agents/weak_league.py): five tables of one profile, one mixed table
    **{f"weak_{k}": [f"weak:{k}"] * 5 for k in ("station", "passive", "lag", "fitfold", "beginner")},
    "weak_mixed": ["weak:station", "weak:passive", "weak:lag", "weak:fitfold", "weak:beginner"],
}
