"""T1 thought records: no behaviour change, faithful replay, information boundary, counterfactuals, T2 checks."""
import json
import random
from pathlib import Path

import pytest

from poker.environment.game import play_hand
from poker.thought import counterfactual as cf
from poker.thought import explain
from poker.thought.record import obs_from_raw, view
from poker.thought.recorder import Thinking
from tournaments.opponents import make
from tournaments.runner import deck_for
from tournaments.seating import rotations

ROOT = Path(__file__).resolve().parents[1]
PPO = ROOT / "training/checkpoints/ppo_s48.npz"
SOFT = ["random", "station", "tight", "aggressive", "balanced"]


def _play(subject, table, decks=3, seed=436, deck_fn=None):
    agents = [subject] + [make(o, seed * 10 + 1 + j) for j, o in enumerate(table)]
    actions = []
    inner = subject.inner if isinstance(subject, Thinking) else subject
    orig = inner.act

    def act(obs):
        a = orig(obs)
        actions.append((a.kind, a.amount))
        return a
    inner.act = act
    for k in range(decks):
        deck = (deck_fn or deck_for)(seed, k)
        for r, rot in enumerate(rotations(6)):
            for i, ag in enumerate(agents):
                ag.rng.seed(seed * 1_000_003 + k * 31 + i * 7 + r)
            play_hand([agents[a] for a in rot], deck, rng=random.Random(seed + k * 6 + r))
    return actions


SPECS = ["mathematical"] + ([f"neural:{PPO}"] if PPO.exists() else [])


@pytest.mark.parametrize("spec", SPECS)
def test_recording_does_not_change_actions(spec):
    plain = _play(make(spec, 4360), SOFT)
    recs = []
    traced = _play(Thinking(make(spec, 4360), recs), SOFT)
    assert plain == traced and len(recs) == len(traced)


def _records(spec, table=SOFT, decks=3, deck_fn=None):
    recs = []
    _play(Thinking(make(spec, 4360), recs), table, decks, deck_fn=deck_fn)
    return [json.loads(json.dumps(r)) for r in recs]  # as stored on disk


def test_e1a_record_replays_to_the_same_decision():
    from poker.agents.mathematical import MathematicalAgent
    recs = _records("mathematical")
    assert recs
    for r in recs:
        a = MathematicalAgent(0, samples=r["agent"]["samples"], adapt=r["agent"]["adapt"], params=r["agent"]["params"])
        draws = iter([r["decision"]["random_draw"]] if r["decision"]["random_draw"] is not None else [])
        act = a._decide(obs_from_raw(r["replay"]["obs"]), r["replay"]["est"], lambda: next(draws))
        assert a.last["why"] == r["decision"]["reason"]
        assert ("fold" if act.kind == "f" else "x") == ("fold" if r["decision"]["action"] == "fold" else "x")
        fired = [x for x in r["evaluation"]["rules_tested"] if x["passed"] and x["kind"] == "action"]
        assert r["decision"]["rule_fired"] == (fired[-1]["rule"] if fired else None)


@pytest.mark.parametrize("spec", SPECS)
def test_records_hold_only_cards_the_agent_could_see(spec):
    for r in _records(spec):
        seen = set(r["observation"]["hole"]) | set(r["observation"]["board"])
        body = json.dumps({k: v for k, v in view(r).items() if k != "review"})
        cards = {c for c in json.loads(json.dumps(body)).replace('"', " ").split() if len(c) == 2
                 and c[0] in "23456789TJQKA" and c[1] in "cdhs"}
        assert cards <= seen
        pub = json.dumps(view(r, "public"))
        if not r["review"]["my_cards_shown"]:
            assert not any(c in pub for c in r["observation"]["hole"])


def test_hidden_card_invariance():
    """Card-blind opponents (random), same board, completely different opponent hole cards: the agent's
    record before the review (which may contain cards shown at showdown) must not change. A fresh agent per hand:
    after a showdown the public information (who showed) can legitimately differ."""
    table = ["random"] * 5
    for spec in SPECS:
        out = []
        for swap in (False, True):
            recs = []
            for k in range(12):
                agents = [Thinking(make(spec, 4360), recs)] + [make(o, 4361 + j) for j, o in enumerate(table)]
                d = list(deck_for(436, k))
                if swap:  # seats 1-5 get unused cards (deck[20:30]); board cards (deck[12:20]) unchanged
                    d = d[:2] + d[20:30] + d[12:20] + d[2:12] + d[30:]
                for i, ag in enumerate(agents):
                    ag.rng.seed(1000 * k + i)
                play_hand(agents, d, rng=random.Random(k))
            out.append([json.dumps({x: y for x, y in r.items() if x != "review"}, sort_keys=True) for r in recs])
        assert len(out[0]) >= 12 and out[0] == out[1]


def test_counterfactuals():
    recs = _records("mathematical", decks=4)
    folds = [r for r in recs if r["decision"]["action"] == "fold" and "eq" in r["replay"]["est"]]
    assert folds
    out = cf.e1a(folds[0], eq=0.99)
    assert out["counterfactual"]["action"] != "fold"
    with pytest.raises(cf.Unsupported):
        cf.e1a(folds[0], bluff_probability=0.3)
    with pytest.raises(cf.Unsupported):
        cf.outcome(folds[0], "call")
    rng_free = [r for r in recs if "widths" in r["replay"]["est"]][0]
    w = cf.e1a(rng_free, widths=[0.05] * len(rng_free["replay"]["est"]["widths"]))
    assert w["equity"]["changed_range"] < w["equity"]["recorded_range_reestimated"] + 0.05
    calls = [r for r in recs if r["review"].get("counterfactual_fold_bb") is not None]
    assert all(r["review"]["counterfactual_fold_bb"] <= 0 for r in calls)


def test_template_is_grounded_and_checker_catches_inventions():
    recs = _records("mathematical") + (_records(SPECS[1]) if len(SPECS) > 1 else [])
    for r in recs:
        res = explain.check(explain.template(r), r)
        assert res["grounded"], (explain.template(r), res)
    r = next(x for x in recs if x["agent"]["kind"] == "e1a" and "equity" in x["interpretation"]["hand"])
    bad = explain.check("It called because the opponent bluffs 21% of the time and equity was 38%.", r)
    assert not bad["grounded"]
    assert explain.check("The agent did not estimate a bluff probability.", r)["ungrounded_concepts"] == []
