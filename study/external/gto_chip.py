"""Same spots solved as chip EV (no ICM, card removal on) to split range error from ICM-threshold error."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gto_spot import build_config, solve, walk_to_hero, hero_view
spots = json.load(open(sys.argv[1]))
out = []
for s in spots:
    if s["m"] == 2 or s["m"] == 5:
        continue
    cfg, order = build_config(s)
    cfg.pop("icm"); cfg["card_removal"] = True
    _b, st, secs = solve(cfg)
    hv = hero_view(s, order, walk_to_hero(s, order))
    r = {"key": [s["pop"], s["t"], s["rot"], s["h"], s["k"]], "kind": s["kind"], "hole": s["hole"], "secs": round(secs, 1),
         "hero": hv}
    print(json.dumps(r), flush=True); out.append(r)
json.dump(out, open(sys.argv[2], "w"), indent=1)
