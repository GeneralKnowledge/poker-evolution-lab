"""M5 evaluation fields: the adversarial population (poker/agents/adversarial_pop.py). Evaluation only: never
used for training or tuning. Slot 0 is the agent under test.

DEV fields may be used while building. HELD-OUT fields (mixtures and strategies never used in development:
the deceptive profiles, bait-and-switch, show-bluffer and Weak League players mixed with population members)
are for frozen confirmation runs only, so robustness is not defined by the six development characters.
Every changing type also has a fixed twin (",fixed") so results split into "beats the style" and "copes with
the change".
"""
FIELDS_M5 = {  # development
    "adv_mixed": ["adv:mistake", "adv:tilt", "adv:switcher", "adv:sizer", "adv:adapter"],
    "adv_changers": ["adv:switcher", "adv:switcher", "adv:tilt", "adv:drifter", "adv:feeder"],
    "adv_changers_fixed": ["adv:switcher,fixed", "adv:switcher,fixed", "adv:tilt,fixed", "adv:drifter,fixed",
                           "adv:feeder,fixed"],
    "adv_deceivers": ["adv:sizer", "adv:sizer", "adv:randomiser", "adv:adapter", "adv:feeder"],
}
FIELDS_M5_HELDOUT = {  # confirmation only
    "heldout_a": ["baitswitch", "showbluffer", "adv:tilt", "weak:lag", "profile:switch"],
    "heldout_b": ["profile:value", "adv:drifter", "weak:station", "baitswitch", "adv:mistake"],
}

# "Four competent players and one lunatic" (user, 21 Dec 20:54): the Level 1 competent field's first four
# members plus one named behaviour scenario (poker/agents/scenario_pop.py). Development / diagnostic only.
COMPETENT4 = ["style:tight", "style:aggressive", "style:bluffer", "style:positional"]
FIELDS_LUNATIC = {f"lunatic_{k.replace(',', '_')}": COMPETENT4 + [f"scn:{k}"] for k in (
    "premium_jammer", "premium_jammer,gradual", "short_shover", "tilt_spiral", "desperate", "overbettor", "mixer",
    "switcher3", "switcher3,gradual", "conservative", "targeter")}
