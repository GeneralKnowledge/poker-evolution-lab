"""M5 evaluation fields: the adversarial population (poker/agents/adversarial_pop.py). Evaluation only:
never used for training or tuning. Slot 0 is the agent under test."""
FIELDS_M5 = {
    "adv_mixed": ["adv:mistake", "adv:tilt", "adv:switcher", "adv:sizer", "adv:adapter"],
    "adv_changers": ["adv:switcher", "adv:switcher", "adv:tilt", "adv:tilt", "adv:mistake"],
    "adv_deceivers": ["adv:sizer", "adv:sizer", "adv:randomiser", "adv:adapter", "adv:mistake"],
}
