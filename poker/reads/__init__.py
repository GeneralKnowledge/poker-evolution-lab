"""Reading opponents (grand plan M3), basic versions, kept separate as the four-model design asks:

- player.py   player model: who is this? counted tendencies with uncertainty, a soft mixture over six style
              groups, and a change detector that discounts old evidence when behaviour shifts (M5)
- ranges.py   card model: a weighted 1,326-combo range per opponent, updated by every public action
- actions.py  action model: P(fold, call, raise) for an opponent's next action

Only public information and the observer's own cards are used. The decision model (M4) is
poker/agents/ev_agent.py.
"""
