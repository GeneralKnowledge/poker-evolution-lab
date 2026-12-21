"""Decision receipts are logging only, complete, matched to the history and reproducible (M0 "auditable")."""
from research.receipts_check import one


def test_receipts_logging_only_complete_matched():
    field, t, out, dumps = one(("e1b_hu", "weak_mixed", 47, 0))
    n = out["tournaments"]
    assert n == 6 and out["decisions"] > 0
    for k in ("R1", "R2", "R3", "R4", "R5"):
        assert out[k] == n, (k, out)
