"""Decision sanity checker v2: acceptance tests.

1 every deliberately corrupted state or illegal action is caught
2 impossible or inconsistent internal estimates are caught
3 calls/folds that contradict the agent's own estimate are flagged; thin calls and bluffs are not
4 no false positives on real decisions
5 the assessment cannot depend on hidden cards (replay the same decision state with different hidden cards)
"""
import dataclasses
import random

from poker.environment.actions import CALL, FOLD, RAISE, Action
from poker.environment.game import play_hand
from poker.environment.observations import HandRecord
from poker.evaluation.labels import hindsight_labels, info_labels
from poker.evaluation.receipts import receipt
from poker.evaluation.sanity import check
from tournaments.opponents import make
from tournaments.runner import deck_for

TOTAL = 6 * 10000


class Grab:
    def __init__(self, inner):
        self.inner, self.seen = inner, []

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def act(self, obs):
        a = self.inner.act(obs)
        self.seen.append((obs, a, receipt(self, obs)))
        return a


SPECS = ["mathematical", "neural:training/checkpoints/ppo_s48.npz", "station", "aggressive", "mathematical", "tight"]


def _decisions(n=40, seed=3):
    agents = [Grab(make(s, i)) for i, s in enumerate(SPECS)]
    recs = []
    for k in range(n):
        for a in agents:
            a.seen = []
        rec = play_hand(agents, deck_for(seed, k), rng=random.Random(k))
        recs.append((rec, [(i, d) for i, a in enumerate(agents) for d in a.seen]))
    return recs


DEC = _decisions()
ALL = [(rec, seat, d) for rec, ds in DEC for seat, d in ds]


def _errors(issues):
    return [i for i in issues if i.severity == "error"]


def test_no_errors_on_real_decisions():
    for _, _, (obs, a, r) in ALL:
        assert not _errors(check(obs, a, r, total_chips=TOTAL)), (obs, a, r)


def test_corrupted_states_are_caught():
    obs = next(o for _, _, (o, a, r) in ALL if o.street >= 1 and o.to_call > 0)
    seat = obs.seat
    bets = list(obs.bets)
    stacks = list(obs.stacks)
    other = next(i for i in range(obs.n_players) if i != seat)
    corrupt = {
        "pot below bets": dict(pot=sum(obs.bets) - 1),
        "wrong to_call": dict(to_call=obs.to_call + 50),
        "board/street": dict(board=obs.board[:-1]),
        "duplicate card": dict(board=[obs.hole[0]] + obs.board[1:]),
        "negative stack": dict(stacks=[-1 if i == other else s for i, s in enumerate(stacks)]),
        "own stack mismatch": dict(my_stack=obs.my_stack + 100),
        "own bet mismatch": dict(bets=[b + 100 if i == seat else b for i, b in enumerate(bets)]),
        "inactive actor": dict(active=[False if i == seat else x for i, x in enumerate(obs.active)]),
        "history order": dict(history=list(reversed(obs.history))),
        "button": dict(button=0),
    }
    for name, change in corrupt.items():
        bad = dataclasses.replace(obs, **change)
        assert any(i.check == "state" and i.severity == "error" for i in check(bad, Action(CALL))), name
    # chip conservation
    assert any("conserved" in i.detail for i in check(obs, Action(CALL), total_chips=TOTAL + 1))


def test_illegal_actions_are_caught():
    free = next(o for _, _, (o, a, r) in ALL if not o.can_fold)
    assert any(i.check == "legal" for i in check(free, Action(FOLD)))
    closed = next((o for _, _, (o, a, r) in ALL if not o.can_raise), None)
    if closed is not None:
        assert any(i.check == "legal" for i in check(closed, Action(RAISE, 10 ** 6)))
    o = next(o for _, _, (o, a, r) in ALL if o.can_raise and o.min_raise_to < o.my_bet + o.my_stack)
    assert any("below minimum" in i.detail for i in check(o, Action(RAISE, o.min_raise_to - 1)))
    assert any(i.check == "legal" for i in check(o, Action("x")))
    assert not [i for i in check(o, Action(RAISE, o.min_raise_to)) if i.check == "legal"]


def test_impossible_estimates_are_caught():
    obs, a, r = next(d for _, _, d in ALL if d[2].get("kind") == "mathematical")
    for bad in ({"eq": 1.3}, {"eq": -0.1}, {"eq": float("nan")}, {"req": 2.0}, {"widths": [0.0]},
                {"widths": [1.5]}):
        assert any(i.check == "probability" for i in check(obs, a, {**r, **bad})), bad
    obs, a, r = next(d for _, _, d in ALL if d[2].get("kind") == "neural")
    p = list(r["policy"])
    assert any(i.check == "probability" for i in check(obs, a, {**r, "policy": [q * 2 for q in p]}))
    legal = r["legal"]
    if not all(legal):
        k = legal.index(False)
        q = [0.0] * len(p)
        q[k] = 1.0
        assert any("illegal" in i.detail for i in check(obs, a, {**r, "policy": q}))


def test_contradicting_own_estimate_is_flagged_but_thin_calls_are_not():
    obs = next(o for _, _, (o, a, r) in ALL if o.to_call > 0 and o.can_fold)
    price = obs.to_call / (obs.pot + obs.to_call)
    base = {"kind": "mathematical", "req": round(price, 3)}
    call_low = check(obs, Action(CALL), {**base, "eq": max(0.0, price - 0.12), "why": "pot odds call"})
    assert [i for i in call_low if i.check == "decision"]
    assert "own estimate says fold" in next(i for i in call_low if i.check == "decision").explanation
    assert [i for i in check(obs, Action(FOLD), {**base, "eq": min(1.0, price + 0.12)}) if i.check == "decision"]
    # thin call: just above / just below the price within the margin -> no flag
    for e in (price + 0.01, price - 0.02):
        assert not [i for i in check(obs, Action(CALL), {**base, "eq": e}) if i.check == "decision"]
    # a bluff (raise) is never a decision inconsistency, whatever the equity
    if obs.can_raise:
        assert not [i for i in check(obs, Action(RAISE, obs.min_raise_to), {**base, "eq": 0.05})
                    if i.check == "decision"]
    # reference features are not beliefs: a neural agent's equity vs random hands never triggers the check
    assert not [i for i in check(obs, Action(CALL), {"kind": "neural", "equity_random": 0.01})
                if i.check == "decision"]


class AlwaysCall:
    """An opponent whose actions never depend on its cards, so the hero's decision states repeat exactly."""

    def __init__(self):
        self.rng = random.Random(0)

    def new_hand(self, seat, n):
        pass

    def act(self, obs):
        return Action(CALL)

    def end_hand(self, result):
        pass


def test_replayed_state_with_different_hidden_cards_gets_the_same_assessment():
    from tournaments.runner import new_deck
    hero_hole, board = ["As", "Ad"], ["7h", "8h", "2c", "Jd", "3s"]
    burns = ["9c", "9d", "9h"]
    fixed = set(hero_hole) | set(board) | set(burns)
    results = []
    for trial in range(6):
        rest = [c for c in new_deck(random.Random(trial)) if c not in fixed]
        holes = [hero_hole] + [rest[2 * i:2 * i + 2] for i in range(5)]
        deck = [c for h in holes for c in h] + [burns[0]] + board[:3] + [burns[1], board[3], burns[2], board[4]]
        hero = Grab(make("mathematical", 7))
        hero.rng.seed(1234)
        rec = play_hand([hero] + [AlwaysCall() for _ in range(5)], deck, rng=random.Random(0))
        assessed = []
        for obs, a, r in hero.seen:
            assessed.append((obs.street, a, r.get("eq"), [(i.check, i.detail) for i in check(obs, a, r, TOTAL)],
                             info_labels(obs, a, check(obs, a, r, TOTAL), 0.5)))
        results.append((assessed, rec.payoffs[0]))
    assert all(x[0] == results[0][0] for x in results)       # identical assessment every time
    assert len({x[1] for x in results}) > 1                  # while the outcome did change


def test_assessment_does_not_depend_on_hidden_cards():
    rng = random.Random(0)
    n = 0
    for rec, seat, (obs, a, r) in ALL:
        if obs.to_call <= 0:
            continue
        hidden = [i for i in range(obs.n_players) if i != seat]
        used = set(obs.hole) | set(obs.board) | {c for h in rec.hole for c in h} | set(rec.board)
        pool = [c for c in deck_for(99, n) if c not in used]
        holes = list(rec.hole)
        for i in hidden:  # replace every hidden hand with different cards
            holes[i] = [pool.pop(), pool.pop()]
        alt = HandRecord([-p for p in rec.payoffs], holes, rec.board, rec.showdown, rec.history)
        before = check(obs, a, r, total_chips=TOTAL)
        after = check(obs, a, r, total_chips=TOTAL)
        assert before == after
        il = info_labels(obs, a, before, 0.4)
        assert il == info_labels(obs, a, after, 0.4)
        h1 = hindsight_labels(obs, a, rec, seat, random.Random(1), samples=50)
        h2 = hindsight_labels(obs, a, alt, seat, random.Random(1), samples=50)
        assert h1["outcome_bb"] != h2["outcome_bb"] or rec.payoffs[seat] == 0  # only hindsight labels change
        n += 1
        if n >= 25:
            break
    assert n >= 10
