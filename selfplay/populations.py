"""Named six-player populations for self-play (user, 22 Dec 11:19). Slot 0 is always the agent under study
(the candidate when one is given, else L1.1). Seats rotate inside every block (sng.runner.seating_for), so every
slot plays every seat on the same cards.

Purpose separates the three experiment types:
  diagnostic   short runs for replay inspection and pathology detection (any population)
  evaluation   full tournament evaluation; only these populations count as ordinary benchmark fields
  adversarial  purpose-built exploiters of the candidate; NEVER mixed into evaluation, never used for tuning
               (otherwise we train the player to beat the exact opponents used to judge it)

    POPULATIONS[name] -> {"slots": [6 specs or role tokens], "roles": [...], "purpose": ..., "what": ...}
Role tokens: "@ref" = the current Level 1 reference (poker.reference.CURRENT, L1.1), "@cand" = the candidate
(given on the command line; defaults to the reference so a population is always playable).
"""
from __future__ import annotations

from poker.reference import CURRENT

REF, CAND = "@ref", "@cand"

POPULATIONS = {
    "mirror": {
        "slots": [CAND, REF, REF, REF, REF, REF], "purpose": "diagnostic",
        "what": "six identical references (with no candidate given): pure self-play, every pathology is our own"},
    "ref5_cand": {
        "slots": [CAND, REF, REF, REF, REF, REF], "purpose": "evaluation",
        "what": "five references and one candidate (without --candidate it is identical to mirror; diagnose skips it)"},
    "lab_default": {
        "slots": [CAND, REF, REF, REF, REF, "persona:F"], "purpose": "evaluation",
        "what": "the user's seat table: four references, the candidate, one different archetype (F)"},
    "mixed_competent": {
        "slots": [CAND, "style:tight", "style:aggressive", "style:positional", "style:adaptive", "icm0"],
        "purpose": "evaluation", "what": "mixed competent opponents (different styles, all read opponents)"},
    "competent_lunatic": {
        "slots": [CAND, "style:tight", "style:positional", "style:adaptive", "icm0", "scn:overbettor"],
        "purpose": "evaluation", "what": "four competent opponents and one lunatic (1.5-2x pot with any hand)"},
    "personalities": {
        "slots": [CAND, "persona:A", "persona:B", "persona:C", "persona:D", "persona:F"], "purpose": "evaluation",
        "what": "personalities A-D and F around the candidate (E = icm0 is in mixed_competent)"},
    "overlapping": {
        "slots": [CAND, "arch:mixed_human", "arch:impulsive_gambler", "arch:ace_believer", "arch:trapper",
                  "arch:overconfident"],
        "purpose": "evaluation", "what": "several overlapping behavioural traits per player (Human Behaviour Layer)"},
    "changing": {
        "slots": [CAND, "scn:switcher3", "adv:tilt", "adv:drifter", "arch:fit_or_fold_nit,shift=tilter@25",
                  "scn:tilt_spiral"],
        "purpose": "evaluation", "what": "opponents that change behaviour during the tournament (abrupt, gradual, "
                                         "loss-triggered); truth logged for adaptation scoring"},
    "changing_fixed": {
        "slots": [CAND, "scn:switcher3,fixed", "adv:tilt,fixed", "adv:drifter,fixed",
                  "arch:fit_or_fold_nit", "scn:tilt_spiral,fixed"],
        "purpose": "evaluation", "what": "fixed twins of 'changing' (same styles, change switched off): splits "
                                         "'beats the style' from 'copes with the change'"},
    "exploiters": {
        "slots": [CAND, "x1", "x2", "x3", "adv:adapter", "scn:targeter"], "purpose": "adversarial",
        "what": "exploitative agents that target known weaknesses (size reader, over-fold attacker, trap, "
                "adapter, per-opponent targeter)"},
    # O3 generalisation fields: opponents the O3 reader was never fitted on (copied from research/level1_fields.py
    # and research/m5_fields.py; the held-out M5 fields are for frozen confirmation runs only)
    "gen_soft": {"slots": [CAND, "random", "station", "tight", "aggressive", "balanced"], "purpose": "generalisation",
                 "what": "Level 1 'soft' field (E1 fixtures)"},
    "gen_deceptive": {"slots": [CAND, "profile:value", "profile:bluffer", "profile:switch", "baitswitch", "showbluffer"],
                      "purpose": "generalisation", "what": "Level 1 'deceptive' field"},
    "gen_weak_mixed": {"slots": [CAND, "weak:station", "weak:passive", "weak:lag", "weak:fitfold", "weak:beginner"],
                       "purpose": "generalisation", "what": "Level 1 'weak_mixed' field (Weak Player League)"},
    "gen_adv_deceivers": {"slots": [CAND, "adv:sizer", "adv:sizer", "adv:randomiser", "adv:adapter", "adv:feeder"],
                          "purpose": "generalisation", "what": "M5 'adv_deceivers' field (size and line deceivers)"},
    "gen_heldout_a": {"slots": [CAND, "baitswitch", "showbluffer", "adv:tilt", "weak:lag", "profile:switch"],
                      "purpose": "generalisation", "what": "M5 held-out field A (confirmation runs only)"},
    "gen_heldout_b": {"slots": [CAND, "profile:value", "adv:drifter", "weak:station", "baitswitch", "adv:mistake"],
                      "purpose": "generalisation", "what": "M5 held-out field B (confirmation runs only)"},
}


def resolve(name: str, candidate: str | None = None, reference: str = CURRENT) -> dict:
    """Concrete lineup and role labels of a population."""
    p = POPULATIONS[name]
    cand = candidate or reference
    lineup, roles = [], []
    for s in p["slots"]:
        if s == CAND:
            lineup.append(cand)
            roles.append("candidate" if candidate else "reference")
        elif s == REF:
            lineup.append(reference)
            roles.append("reference")
        else:
            lineup.append(s)
            roles.append(s)
    return {"name": name, "lineup": lineup, "roles": roles, "purpose": p["purpose"], "what": p["what"],
            "candidate": candidate, "reference": reference}


def evaluation_populations() -> list[str]:
    return [k for k, v in POPULATIONS.items() if v["purpose"] == "evaluation"]
