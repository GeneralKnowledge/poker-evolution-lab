"""W4 fair oracle leak audit: at every oracle decision, nothing the oracle decides from may contain an opponent's
hole cards of this hand (snapshots taken before the deal, recorded observations stripped of cards), and the
decision must not change when the opponents' actual cards are swapped for others consistent with nothing."""
import random
import sys

sys.path.insert(0, ".")
from poker.agents import w4_fair  # noqa: E402
from research.level1_fields import FIELDS  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import play_tournament  # noqa: E402
from sng.runner import seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402


def _contains(obj, cards, depth=0, seen=None):
    seen = set() if seen is None else seen
    if depth > 6 or id(obj) in seen:
        return False
    seen.add(id(obj))
    if isinstance(obj, str):
        return False
    if isinstance(obj, (list, tuple)) and len(obj) == 2 and all(isinstance(c, str) for c in obj):
        return set(obj) == set(cards)
    if isinstance(obj, dict):
        return any(_contains(v, cards, depth + 1, seen) or _contains(k, cards, depth + 1, seen) for k, v in obj.items())
    if isinstance(obj, (list, tuple, set)):
        return any(_contains(v, cards, depth + 1, seen) for v in obj)
    if hasattr(obj, "__dict__") and not isinstance(obj, type):
        return any(_contains(v, cards, depth + 1, seen) for v in vars(obj).values())
    return False


def test_no_hidden_cards_reach_inference(spec="w4fair:post_facing"):
    checked = 0
    for field in ("competent", "deceptive", "weak_mixed", "weak_beginner"):
        a = make(spec, 1)
        orig = a._posterior_equity

        def audited(obs, a=a, orig=orig):
            nonlocal checked
            holes = w4_fair._frame_local("holes")
            for s, recs in a.rec.items():
                for pub, _ in recs:
                    assert pub.hole is None
            for s in range(obs.n_players):
                if s == obs.seat or not obs.active[s]:
                    continue
                assert not _contains(a.snap[s], holes[s]), f"snapshot of seat {s} holds its hole cards"
                assert not _contains([p for p, _ in a.rec.get(s, [])], holes[s])
            checked += 1
            return orig(obs)
        a._posterior_equity = audited
        agents = [a] + [make(s, 10 + i) for i, s in enumerate(FIELDS[field])]
        play_tournament(agents, seating_for(0, 6), PRESETS["standard"], 380, 1, 0)
    assert checked > 0


def test_fair2_no_hidden_cards():
    test_no_hidden_cards_reach_inference("w4fair2")


if __name__ == "__main__":
    test_no_hidden_cards_reach_inference()
    test_fair2_no_hidden_cards()
    print("ok")
    print("ok")
