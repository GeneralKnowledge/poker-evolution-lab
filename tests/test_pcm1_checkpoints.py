"""Stage 5 gate: the lab's existing PCM1 checkpoints load through compression-core unchanged."""
import os

import numpy as np
import pytest

from compression_core.packing import pcm1

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.mark.parametrize("name", ["bc", "ppo_cloud_it115"])
def test_existing_pcm1_checkpoint_loads_through_core(name):
    path = os.path.join(HERE, "compression", "reference", f"{name}.pcm")
    w, h = pcm1.load(path)
    ref = np.load(os.path.join(HERE, "training", "checkpoints", f"{name}.npz"))
    assert sorted(w) == sorted(ref.files)
    for k in w:
        assert w[k].dtype == ref[k].dtype and np.array_equal(w[k], ref[k]), k
    assert h["meta"]["name"] == name
    # writing the same contents again gives the same file
    assert pcm1.pack(w, h["meta"]) == open(path, "rb").read()
