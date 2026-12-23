"""P7 self-play lab: recorded tournaments are logging-only, complete and replayable; detectors, reports, the
comparison guard and the viewer export run on a small deterministic fixture."""
import json
import os

import pytest

from selfplay.compare import compare
from selfplay.detect import detect, strong_own, walk
from selfplay.personas import DepthShifter, make
from selfplay.populations import POPULATIONS, resolve
from selfplay.record import load_records, plain_digest, play_recorded, run
from selfplay.report import write
from selfplay.viewer import export
from sng.config import PRESETS
from poker.reference import CURRENT

CFG = PRESETS["standard"]


def test_populations_resolve():
    for name in POPULATIONS:
        p = resolve(name)
        assert len(p["lineup"]) == 6 and p["lineup"][0] == CURRENT
        for spec in p["lineup"]:
            make(spec, 1)  # every spec builds
    p = resolve("ref5_cand", candidate="e1b_hu")
    assert p["lineup"] == ["e1b_hu"] + [CURRENT] * 5 and p["roles"][0] == "candidate"
    assert resolve("lab_default")["lineup"][5] == "persona:F"


def test_recorded_tournament_is_logging_only_and_complete():
    lineup = resolve("personalities")["lineup"]
    rec = play_recorded(lineup, 300, 0, 2, CFG)
    hist = rec["history"]
    assert plain_digest(lineup, 300, 0, 2, CFG) == hist["digest"]
    assert len(rec["decisions"]) == sum(len(hd["actions"]) for hd in hist["hands"])
    assert {d["e"] for d in rec["decisions"]} == set(range(6))
    assert all(isinstance(d["why"], dict) for d in rec["decisions"])
    assert all(d["why"].get("why") for d in rec["decisions"] if d["e"] == 0)  # the reference explains itself
    assert rec["truth"][5]["class"] == "DepthShifter" and rec["truth"][5]["switch_log"]
    again = play_recorded(lineup, 300, 0, 2, CFG)
    assert json.dumps(again, sort_keys=True) == json.dumps(rec, sort_keys=True)


def test_depth_shifter_modes():
    a = DepthShifter(1)
    from poker.environment.observations import Obs
    def obs(stack, left=6):
        return Obs(seat=0, n_players=left, hole=["As", "Kd"], board=[], street=0, pot=30, to_call=20, my_bet=0,
                   my_stack=stack, bets=[0] * left, stacks=[stack] + [1500] * (left - 1), active=[True] * left,
                   can_fold=True, can_raise=True, min_raise_to=40, max_raise_to=stack, bb=20, history=[], button=left - 1,
                   players=[f"P{i}" for i in range(left)], start_stacks=[stack] + [1500] * (left - 1),
                   tournament={"left": left, "paid": 3})
    assert a._choose(obs(1500))[0] == "tight"
    assert a._choose(obs(500))[0] == "loose_passive"
    assert a._choose(obs(200))[0] == "aggressive"
    assert a._choose(obs(3000, left=4))[0] == "aggressive"  # big stack on the bubble


def test_walk_and_strong_own():
    hd = {"seats": [4, 1, 3], "stacks": [7558, 1040, 402], "antes": [15, 15, 15], "blinds": [75, 150, 0],
          "actions": [[0, 2, "r", 375], [0, 0, "f", 0], [0, 1, "c", 225], [1, 1, "r", 650], [1, 2, "c", 12]]}
    steps = list(walk(hd))
    assert steps[0][2] == 12  # the button's raise left it 12 chips
    assert steps[-1][1][0] == [90, 1040, 390] and steps[-1][2] == 0
    assert strong_own(["Ah", "Ad"], ["As", "7c", "2d"]) and strong_own(["Ah", "7d"], ["As", "7c", "2d"])
    assert not strong_own(["Ah", "Kd"], ["As", "7c", "7d"])


@pytest.fixture(scope="module")
def tiny(tmp_path_factory):
    d = str(tmp_path_factory.mktemp("p7") / "mirror")
    meta = run("mirror", 300, 1, d, workers=1, verify=2, progress=False)
    return d, meta


def test_run_report_and_viewer(tiny):
    d, meta = tiny
    assert meta["verified_logging_only"] == 2
    recs = list(load_records(d))
    assert [(r["t"], r["rotation"]) for r in recs] == [(0, r) for r in range(6)]
    det = detect(recs)
    assert det["decisions"] == sum(len(r["decisions"]) for r in recs)
    assert all(ld["note"].startswith("investigation lead") for ld in det["leads"])
    rep = write(d)
    assert os.path.exists(os.path.join(d, "report.md"))
    assert len(rep["slots"]) == 6 and rep["slots"][0]["by_position"]
    html = open(export(d, t=0, rotation=1)).read()
    assert "/*__DATA__*/null" not in html and '"rotation":1' in html


def test_compare_refuses_adversarial(tmp_path):
    with pytest.raises(ValueError):
        compare("e1b_hu", 300, 1, str(tmp_path), populations=["exploiters"])


def test_investigations_run(tiny):
    from selfplay.investigate import adaptation, common, equity, instability, openfold, sizing
    import random
    d, _ = tiny
    assert common.true_equity([["As", "Ad"], ["Kc", "Kd"]], ["2c", "7d", "9h", "3s"], 0, 10, random.Random(1)) > 0.9
    rows = equity.collect(d, [CURRENT], post_cap=0.05, precise=200, workers=1, pre_cap=0.05)
    assert rows and all(0 <= r["c"] <= 1 for r in rows)
    assert equity.analyse(rows)["all"]["n"] == len(rows)
    r, n, rates = openfold.collect(d, [CURRENT], workers=1)
    assert openfold.analyse(r, n, rates)["tournaments"] == 6
    r, n = sizing.collect(d, [CURRENT], workers=1)
    assert sizing.analyse(r, n)["tournaments"] == 6
    r, n, ok = instability.collect(d, CURRENT, rate=0.02, repeats=3, precise=300, max_tournaments=1, workers=1)
    assert ok == 1  # probing deep copies leaves the replay identical
    instability.analyse(r, n, ok, 0.02, 6)
    assert adaptation.analyse(adaptation.collect(d, d, CURRENT))["all"]["switches"] == 0  # mirror has no switches


def test_rangecal_read_only():
    """O1: the observer wrapper leaves the tournament unchanged and its rows line up with the history."""
    import random

    from selfplay.investigate import rangecal
    from sng.config import PRESETS
    lineup = resolve("mixed_competent")["lineup"]
    rows, checked, mism = rangecal._job((lineup, 302, 0, PRESETS["standard"].to_dict(), 0.1, 0.05, 100, 1, False))
    assert checked == 1 and mism == 0
    assert rows and all(0 <= r["c"] <= 1 and r["nllF"] > 0 for r in rows)
    d = rangecal.l1_range(0.2, 0.5, ["2c", "7d", "9h"], {"As", "Ad", "2c", "7d", "9h"})
    assert abs(sum(d.values()) - 1) < 1e-9
    assert 0 <= rangecal.mixture_equity(["As", "Ad"], ["2c", "7d", "9h"], [d], 50, random.Random(1)) <= 1
    assert rangecal.analyse(rows)["all"]["n"] == len(rows)


def test_o2_changes_only_its_own_equity():
    """Importing O2 leaves every other agent bit-identical; O2 itself uses the observer and differs."""
    import subprocess
    import sys
    code = ("import sys; sys.path.insert(0, '.'); {imp}"
            "from selfplay.record import plain_digest; from sng.config import PRESETS; "
            "print(plain_digest(['e1b_hu_sc','style:tight','style:aggressive','style:positional','style:adaptive','icm0'],"
            " 302, 0, 0, PRESETS['standard']))")
    plain = subprocess.run([sys.executable, "-c", code.format(imp="")], capture_output=True, text=True).stdout
    with_o2 = subprocess.run([sys.executable, "-c", code.format(imp="import selfplay.candidates.o2; ")],
                             capture_output=True, text=True).stdout
    assert plain and plain == with_o2
    from selfplay.record import play_recorded
    from sng.config import PRESETS
    rec = play_recorded(["o2", "e1b_hu_sc", "e1b_hu_sc", "e1b_hu_sc", "e1b_hu_sc", "e1b_hu_sc"], 302, 0, 0,
                        PRESETS["standard"])
    inputs = [d["why"].get("equity_input") for d in rec["decisions"] if d["e"] == 0 and isinstance(d["why"], dict)
              and "eq" in d["why"]]
    assert inputs and inputs.count("observer") >= 0.9 * len(inputs)


def test_hiit_conditions(tiny):
    """HIIT: probes leave the replay identical; the oracle's equity tracks the truth; size never moves L1.1."""
    from selfplay.investigate import hiit
    d, _ = tiny
    rows, cf, same, n, unm = hiit.collect(d, rate=0.2, repeats=2, max_tournaments=2, workers=1)
    assert same == n == 2 and rows
    res = hiit.analyse(rows, cf, same, n, unm)
    eq = res["equity_vs_truth_facing_bet"]
    if eq["B"]["n"]:
        assert eq["B"]["mae"] < eq["A"]["mae"]
    size = res["behavioural_counterfactuals"].get("size", {})
    assert size.get("n", 0) == 0 or size["share_changed"] == 0


def test_o3read_reader(tiny):
    """O3-read: events label sizes and lines, the fitted reader gives a proper distribution, and scoring runs."""
    import json as _json
    from selfplay.investigate import o3read
    d, _ = tiny
    assert o3read.hand_class(("Ah", "Kd"), ["Ac", "7s", "2d"]) == "toppair"
    assert o3read.hand_class(("9h", "8h"), ["7h", "6c", "2h"]) == "draw"
    assert o3read.hand_class(("2c", "3d"), ["Ah", "As", "Kd", "Kh", "Qc"]) == "air"
    m = _json.loads(_json.dumps(o3read.fit([d], workers=1, exclude=None)))
    assert m["events"] > 0 and set(m["tables"]) == set(o3read.LEVELS)
    rows = o3read.score(d, m, samples=50, workers=1)
    for r in rows:
        for v in r["r"].values():
            assert 0.0 <= v["eq"] <= 1.0 and v["nll"] > 0
    if rows:
        assert o3read.analyse(rows)["all"]["n"] == len(rows)


def test_o3read_confirm_gates(tiny):
    """O3 confirmation: per-opponent rows are recorded and the decision table always returns one outcome."""
    import json as _json
    from selfplay.investigate import o3read
    d, _ = tiny
    m = _json.loads(_json.dumps(o3read.fit([d], workers=1, exclude=None)))
    rows = o3read.score(d, m, samples=50, workers=1)
    assert all(len(r["opps"]) == r["n_opp"] for r in rows)
    res = o3read.confirm_analysis({"a": rows}, {"x"}, min_opp=1, min_hu=1)
    dec = o3read.decide(res)
    assert dec["outcome"].split(":")[0] in ("generalises across unfamiliar fields",
                                            "pooled improvement but individual regressions",
                                            "helps only certain personalities", "no meaningful improvement")
