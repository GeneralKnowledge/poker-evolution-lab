"""M7 evaluation fields: human-like opponents fitted on real hand histories (poker/agents/humanlike.py).
Evaluation only. Slot 0 is the agent under test. Provenance: historical cash-game play, not SNG play."""
FIELDS_M7 = {
    "humanlike": ["human"] * 5,
    "humanlike_mixed": ["human", "human", "human", "weak:station", "style:tight"],
}
