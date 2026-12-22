"""Replay P0 dev-seed-99 tournaments and capture the hero's observation at named decisions (no rollouts)."""
import json, sys, os
sys.path.insert(0, os.environ.get("PEL_M3H", "/home/user/pel-m3h"))
sys.argv = [sys.argv[0]]
import sng.engine as engine
from sng.config import PRESETS
from sng.engine import derive
from sng.runner import seating_for
from tournaments.opponents import make
from poker.strategy.equity import preflop_percentile_table
sys.path.insert(0, os.environ.get("P0_TOOL_DIR", "/home/user/study"))  # p0_loss_map.py from claude/basics-m3-h
import p0_loss_map as P

SPOTS = [("weak_fitfold",5,5,21,2),("weak_beginner",3,2,8,3),("adv_deceivers",5,4,4,6),("adv_mixed",1,1,34,1),
         ("weak_fitfold",0,3,50,1),("competent",1,1,49,1),("adv_mixed",4,0,23,9),("competent",4,3,28,7),
         ("adv_deceivers",4,2,15,10),("deceptive",4,4,40,9)]
ORIG = engine.play_hand
out = []

def run(pop, t, r, h, k):
    preflop_percentile_table()
    cfg = PRESETS["standard"]
    lineup = [P.HERO] + P.POPULATIONS[pop]
    agents = [make(spec, derive("sng-agent/1", 99, t, r, e) % (2**31)) for e, spec in enumerate(lineup)]
    tap = P.Tap(agents[0]); agents[0] = tap
    ids = {id(a): e for e, a in enumerate(agents)}
    got = {}
    class Stop(Exception): pass
    def hook(hand_agents, deck, **kw):
        ctx = kw.get("context") or {}
        if ctx.get("hand_no") != h:
            return ORIG(hand_agents, deck, **kw)
        ents = [ids[id(a)] for a in hand_agents]
        rec = ORIG(hand_agents, deck, **kw)
        hero = next(i for i, a in enumerate(hand_agents) if isinstance(a, P.Tap))
        for obs, act, why in tap.cur:
            if len(obs.history) == k:
                got.update(obs=obs, act=act, why=why, rec=rec, ents=ents, hero=hero, kw=kw, ctx=ctx)
        raise Stop
    engine.play_hand = hook
    try:
        engine.play_tournament(agents, seating_for(r, cfg.entrants), cfg, 99, t, r)
    except Stop:
        pass
    finally:
        engine.play_hand = ORIG
    o = got["obs"]; rec = got["rec"]; n = len(o.stacks)
    w = got["why"] if isinstance(got["why"], dict) else {}
    return {"spot": [pop, t, r, h, k], "n": n, "hero": got["hero"], "button": o.button, "bb": o.bb,
            "ante": got["kw"].get("ante"), "sb": got["kw"].get("sb"),
            "hole": [str(c) for c in o.hole], "board": [str(c) for c in o.board],
            "stacks": list(o.stacks), "bets": list(o.bets), "active": list(o.active), "pot": o.pot, "to_call": o.to_call,
            "history": [[e.street, e.seat, e.kind, e.amount] for e in o.history],
            "act": [str(got["act"].kind), got["act"].amount],
            "lineup": [lineup[e] for e in got["ents"]],
            "all_holes": [[str(c) for c in hh] if hh else None for hh in rec.hole],
            "prizes": got["ctx"].get("prizes"), "entrants": got["ctx"].get("entrants"),
            "why": {kk: (v if isinstance(v, (int, float, str, list)) else str(v)) for kk, v in w.items()}}

for s in SPOTS:
    try:
        out.append(run(*s))
        print(json.dumps(out[-1])[:600], flush=True)
    except Exception as e:
        print("FAIL", s, repr(e), flush=True)
json.dump(out, open(os.environ.get("OUT", "study/external/results/p0_spots_ctx.json"), "w"), indent=1)
