"""P2 opponent reader: public information only, shrinkage, and switch detection."""
import dataclasses
import random

from poker.environment.observations import PublicResult
from poker.intel.reader import (IndividualModel, PopulationModel, SwitchDetector, context, decisions,
                                legal_classes)


def test_reader_input_has_no_hidden_fields():
    names = {f.name for f in dataclasses.fields(PublicResult)}
    assert "hole" not in names and "deck" not in names
    # shown = cards shown at showdown only; the reader does not read it for action models
    assert "shown" in names


def test_individual_model_shrinks_to_population():
    pop = PopulationModel()
    ctx = (1, "late", "none")
    for _ in range(100):
        pop.observe("x", ctx, "c")
    ind = IndividualModel(pop, k=20)
    p0 = ind.predict("new", ctx)
    assert abs(p0["c"] - pop.predict("new", ctx)["c"]) < 1e-12
    for _ in range(200):
        ind.observe("new", ctx, "r")
    assert ind.predict("new", ctx)["r"] > 0.85


def test_switch_detector_fires_after_style_change():
    rng = random.Random(0)
    pop = PopulationModel()
    ctx = (1, "late", "small")
    for _ in range(1000):
        pop.observe("x", ctx, rng.choice("fcr"))
    det = SwitchDetector(pop, window=40, threshold=8.0)
    for _ in range(300):
        det.observe("p", ctx, "f" if rng.random() < 0.8 else "c")
    assert not det.alarm("p")
    fired = None
    for i in range(200):
        det.observe("p", ctx, "r" if rng.random() < 0.8 else "c")
        if det.alarm("p"):
            fired = i
            break
    assert fired is not None and fired < 60


def test_legal_classes():
    assert legal_classes((0, "blind", "none")) == ("c", "r")
    assert legal_classes((2, "early", "large")) == ("f", "c", "r")
