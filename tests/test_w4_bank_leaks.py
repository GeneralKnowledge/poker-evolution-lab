"""W4 bank-selected oracle leak audit: with diagnostics off, the oracle never reads the table's hole cards (the
only frame lookup it may make is the agent list, to record public actions), its recorded observations carry no
cards, and its identity posterior is keyed by public table names only."""
import sys

sys.path.insert(0, ".")
from poker.agents import w4_fair  # noqa: E402
from research.level1_fields import FIELDS  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import play_tournament  # noqa: E402
from sng.runner import seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402


def test_bank_reads_no_hidden_cards():
    orig = w4_fair._frame_local

    def guarded(name):
        assert name != "holes", "the oracle read the table's hole cards"
        return orig(name)
    w4_fair._frame_local = guarded
    try:
        for field in ("competent", "weak_mixed"):
            a = make("w4bank", 1)
            a.log_path = None
            calls = {"decisions": 0}
            pe = a._posterior_equity

            def audited(obs, a=a, pe=pe):
                for recs in a.rec.values():
                    for pub, _ in recs:
                        assert pub.hole is None
                calls["decisions"] += 1
                return pe(obs)
            a._posterior_equity = audited
            agents = [a] + [make(s, 10 + i) for i, s in enumerate(FIELDS[field])]
            play_tournament(agents, seating_for(0, 6), PRESETS["standard"], 380, 2, 0,
                            names=[f"P{e + 1}" for e in range(6)])
            assert calls["decisions"] > 0
            assert set(a.logpost) <= {f"P{e + 1}" for e in range(6)}
    finally:
        w4_fair._frame_local = orig


if __name__ == "__main__":
    test_bank_reads_no_hidden_cards()
    print("ok")
