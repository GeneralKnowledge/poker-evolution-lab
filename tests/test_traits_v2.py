import random

from poker.reads import traits_v2 as T


def test_posterior_without_evidence_is_prior():
    post = T.posterior({"cells": {}, "vpip": [0, 0]}, {}, prior0=2 / 3)
    for t in T.TRAITS:
        assert abs(T.p_present(post[t]) - (1 / 3) * 6 / 7) < 1e-9  # grid 0.2 holds prior mass but is below 0.3


def test_fit_recovers_linear_effect_and_posterior_finds_trait():
    rng = random.Random(1)
    players = []
    for _ in range(400):
        s = rng.choice([0.0, 0.0, 0.6])
        n = 200
        h = sum(rng.random() < 0.3 + 0.5 * s for _ in range(n))
        players.append({"snap": {"cells": {"post_open|N": [h, n]}, "vpip": [20, 100]},
                        "strength": {"concealment": s} if s else {}})
    tables = T.fit(players, ridge=0.1)
    tb = tables["post_open|N|mid"]
    assert abs(tb["b"] - 0.3) < 0.03 and abs(tb["d"]["concealment"] - 0.5) < 0.06
    hit = T.posterior({"cells": {"post_open|N": [120, 200]}, "vpip": [20, 100]}, tables)
    miss = T.posterior({"cells": {"post_open|N": [60, 200]}, "vpip": [20, 100]}, tables)
    assert T.p_present(hit["concealment"]) > 0.9 > 0.1 > T.p_present(miss["concealment"])
    assert abs(T.p_present(hit["tilt"]) - (1 / 3) * 6 / 7) < 1e-6  # no mechanism link -> untouched


def test_collector_reads_public_result_only():
    import inspect
    src = inspect.getsource(T.Collector.update)
    assert "hole" not in src  # only res.shown (showdown) cards, never hidden holdings
