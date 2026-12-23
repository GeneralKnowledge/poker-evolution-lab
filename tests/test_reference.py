"""The Level 1 reference versions are immutable: each spec's play is pinned by a fingerprint of 8 SNGs."""
import hashlib
import json

from poker.reference import CURRENT, REFERENCES, VERSION
from research.level1_fields import FIELDS
from sng.config import PRESETS
from sng.engine import play_tournament
from sng.runner import seating_for
from tournaments.opponents import make

PINNED = {"e1b_hu": "a60b13039919810d", "e1b_hu_sc": "7e94fcad9de552ce"}  # L1.0, L1.1 (22 Dec)


def _fingerprint(spec):
    d = hashlib.sha256()
    for t in range(8):  # t = 6 holds a lone short shove that the two versions answer differently
        lineup = [make(spec, 5)] + [make(s, 6 + i) for i, s in enumerate(FIELDS["weak_lag"])]
        h = play_tournament(lineup, seating_for(t % 6, 6), PRESETS["standard"], 62, t, t % 6)
        d.update(json.dumps(h, sort_keys=True, default=str).encode())
    return d.hexdigest()[:16]


def test_every_reference_version_still_plays_exactly_as_when_it_was_recorded():
    for spec, fp in PINNED.items():
        assert _fingerprint(spec) == fp, f"{spec} ({VERSION[spec]}) changed: reference versions are immutable"


def test_one_current_reference_and_old_versions_kept():
    assert CURRENT == "e1b_hu_sc" and VERSION == {"e1b_hu": "L1.0", "e1b_hu_sc": "L1.1"}
    assert [r["status"] for r in REFERENCES].count("current") == 1
    assert set(PINNED) == {r["spec"] for r in REFERENCES}


def test_gate_provenance_names_commit_and_source_hash():
    from poker.reference import provenance
    p = provenance("e1b_hu_sc")
    assert p["version"] == "L1.1" and len(p["source_sha256"]) == 64
    assert p["commit"] is None or len(p["commit"]) == 40


def test_reused_histories_need_matching_provenance():
    import pytest

    from poker.reference import ProvenanceError, check_reuse, provenance
    with pytest.raises(ProvenanceError):
        check_reuse(None, "e1b_hu_sc")  # missing
    rec = provenance("e1b_hu_sc")
    check_reuse(rec, "e1b_hu_sc")  # same code: accepted
    with pytest.raises(ProvenanceError):
        check_reuse({**rec, "code_sha256": "0" * 64}, "e1b_hu_sc")  # game code changed
    with pytest.raises(ProvenanceError):
        check_reuse(rec, "e1b_hu")  # a different reference
