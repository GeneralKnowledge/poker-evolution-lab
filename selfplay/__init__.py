"""P7 Self-Play & Tournament Diagnostics (user, 22 Dec 11:19).

Self-play for DEBUGGING (find strategic mistakes, strange behaviour, inconsistent decisions, tournament
pathologies) is kept apart from self-play for STRENGTH (is a candidate better than L1.1?). Nothing in this
package promotes anything: a candidate becomes a reference only through a frozen pre-registered gate and the
user's decision (experiments/REFERENCE_CHANGELOG.md).

    populations.py  named six-player populations (purpose: diagnostic / evaluation / adversarial)
    personas.py     personalities A-F (contextual, not rigid) and the persona:F depth shifter
    record.py       recorded tournaments: the history plus every agent's decision receipt, joined per decision
    detect.py       automatic pathology detection -> investigation leads (never proof of a mistake)
    report.py       results by population, opponent type, position and stage; calibration; adaptation
    compare.py      candidate vs L1.1 on identical seeds and seatings (no promotion)
    viewer.py       self-contained HTML tournament viewer (what every agent knew, believed and decided)

This package lives outside poker/, sng/ and tournaments/ on purpose: it adds evaluation opponents and analysis
only, so the game-code hash used by gate provenance (poker.reference.code_sha256) does not change.
"""
