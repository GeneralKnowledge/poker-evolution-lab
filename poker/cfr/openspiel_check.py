"""Independent check with OpenSpiel: convert one of our policies to an OpenSpiel TabularPolicy by replaying
OpenSpiel histories in our game (same action and card numbering), then ask OpenSpiel for its exploitability."""
from __future__ import annotations


def to_openspiel(game, policy):
    import pyspiel
    from open_spiel.python import policy as osp

    og = pyspiel.load_game(game.name)
    tab = osp.TabularPolicy(og)

    def rec(s):
        if s.is_terminal():
            return
        if s.is_chance_node():
            for a, _ in s.chance_outcomes():
                rec(s.child(a))
            return
        h = tuple(s.history())
        assert sorted(s.legal_actions()) == sorted(game.legal(h)), (h, s.legal_actions(), game.legal(h))
        probs = tab.policy_for_key(s.information_state_string())
        sigma = policy[game.infokey(h)]
        probs[:] = 0
        for a, p in sigma.items():
            probs[a] = p
        for a in s.legal_actions():
            rec(s.child(a))

    rec(og.new_initial_state())
    return og, tab


def openspiel_exploitability(game, policy):
    from open_spiel.python.algorithms import exploitability as ex

    og, tab = to_openspiel(game, policy)
    return ex.exploitability(og, tab)
