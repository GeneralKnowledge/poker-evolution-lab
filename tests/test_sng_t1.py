"""SNG-T1 tournament policy plumbing (no torch needed): features, ICM reward bookkeeping, teacher mapping."""
import numpy as np

from poker.agents.neural import ACTIONS, legal_mask
from poker.agents.sng_neural import SNG_NAMES, TOURNAMENT_NAMES, SNGNeuralAgent, hand_icm
from poker.environment.actions import CALL, FOLD, RAISE, Action
from poker.representation.features import NAMES
from sng.config import PRESETS
from sng.engine import play_tournament
from sng.replay import check_history
from sng.runner import seating_for
from sng.scenarios import decision_obs
from tournaments.opponents import make
from training.sng_t1 import _discrete


def random_weights(seed=0, hidden=16):
    r = np.random.default_rng(seed)
    d = len(SNG_NAMES)
    return {"mu": np.zeros(d, np.float32), "sd": np.ones(d, np.float32),
            "W1": r.normal(0, .3, (d, hidden)).astype(np.float32), "b1": np.zeros(hidden, np.float32),
            "W2": r.normal(0, .3, (hidden, hidden)).astype(np.float32), "b2": np.zeros(hidden, np.float32),
            "Wp": r.normal(0, .3, (hidden, len(ACTIONS))).astype(np.float32), "bp": np.zeros(len(ACTIONS), np.float32),
            "Wv": r.normal(0, .3, (hidden, 1)).astype(np.float32), "bv": np.zeros(1, np.float32),
            "feature_samples": np.int64(16)}


def test_features_have_the_declared_shape_and_are_finite():
    ag = SNGNeuralAgent(1, random_weights())
    o = decision_obs([4, 10, 25, 30, 12, 8], 3, ["As", "Kh"], ante_bb=0.125)
    x = ag.features(o)
    assert x.shape == (len(NAMES) + len(TOURNAMENT_NAMES),) and np.isfinite(x).all()
    t = dict(zip(SNG_NAMES, x))
    assert t["t_left_frac"] == 1.0 and t["t_bubble"] == 0.0 and t["t_ante_frac"] > 0


def test_hand_icm_pays_a_busted_player_its_place():
    o = decision_obs([10, 10, 10, 10], 0, ["As", "Kh"], prizes=(3, 1.8, 1.2, 0, 0, 0))
    assert hand_icm(o, [0, 20, 10, 10]) == 0.0  # 4 left -> busted 4th = no prize
    o3 = decision_obs([10, 10, 10], 0, ["As", "Kh"], prizes=(3, 1.8, 1.2, 0, 0, 0))
    assert hand_icm(o3, [0, 20, 10]) == 1.2  # busted on 3 left -> 3rd prize


def test_icm_rewards_are_per_hand_and_bounded():
    """One ICM change per hand (shared by that hand's decisions), within the prize range; history replays."""
    w = random_weights(3)
    agents = [SNGNeuralAgent(11, w, record=True)] + [make(s, 20 + i) for i, s in
                                                      enumerate(["tight", "station", "aggressive", "balanced", "icm0"])]
    h = play_tournament(agents, seating_for(2, 6), PRESETS["standard"], 10_000_001, 0, 0)
    assert check_history(h) == []
    per_hand = {hn: d for *_, d, hn in agents[0].buffer}
    assert per_hand and all(-1.0 - 1e-9 <= d <= 3.0 for d in per_hand.values())
    assert len(agents[0].buffer) >= len(per_hand)


def test_teacher_actions_map_to_legal_discrete_actions():
    o = decision_obs([10] * 6, 2, ["As", "Ah"])
    m = legal_mask(o)
    assert _discrete(o, Action(FOLD), m) == 0
    assert _discrete(o, Action(CALL), m) == 1
    assert _discrete(o, Action(RAISE, o.max_raise_to), m) == 5
    k = _discrete(o, Action(RAISE, o.min_raise_to), m)
    assert m[k] and k in (2, 3, 4, 5)


def test_sngnet_is_deterministic_for_a_seed(tmp_path):
    p = tmp_path / "w.npz"
    np.savez(p, **random_weights(5))
    hs = []
    for _ in range(2):
        agents = [make(f"sngnet:{p}", 7)] + [make("mathematical", 8 + i) for i in range(5)]
        hs.append(play_tournament(agents, seating_for(0, 6), PRESETS["standard"], 31, 0, 0)["digest"])
    assert hs[0] == hs[1]
