"""Opponent fields for W4 inference work: the Level 1 / W1 fields (familiar: the learned table v0 is fitted on them)
and UNFAMILIAR fields built only from programs that appear in none of them (generalisation checks)."""
from research.m5_fields import FIELDS_M5
from research.w1_play import W1_FIELDS

UNFAMILIAR = {
    "u_adv_mixed": FIELDS_M5["adv_mixed"],
    "u_adv_deceivers": FIELDS_M5["adv_deceivers"],
    "u_arch_a": ["arch:ace_believer", "arch:wild_slowplayer", "arch:frightened_tight", "arch:impulsive_gambler",
                 "arch:tilter"],
    "u_arch_b": ["arch:overconfident", "arch:sticky_with_big_folds", "arch:fit_or_fold_nit", "arch:trapper",
                 "arch:mixed_human"],
    "u_human": ["human"] * 5,
    "u_math": ["icm0", "mathematical", "scn:overbettor", "scn:short_shover", "scn:premium_jammer"],
}
ALL_FIELDS = {**W1_FIELDS, **UNFAMILIAR}
_familiar = {s for f in W1_FIELDS.values() for s in f}
assert not any(s in _familiar for f in UNFAMILIAR.values() for s in f)
