"""Pick L1.1 preflop decisions from P7 O2-9942 reference-arm records for GTOpen spot checks.
Kinds: (A) calls of a lone first-in shove with true equity < price; (B) folds to a lone shove with equity > price;
(C) first-in opens with 4 left (bubble). Chip EV vs actual holdings (retrospective)."""
import gzip, json, os, random, sys
sys.path.insert(0, os.environ.get("PEL_P7", "."))
from selfplay.investigate.common import true_equity
from selfplay.detect import walk

ROOT = "/mnt/project-files/poker-p7/o2-9942"
POPS = ["lab_default", "mixed_competent", "competent_lunatic", "overlapping", "personalities"]
out = []
rng = random.Random(1)
for pop in POPS:
    for line in gzip.open(f"{ROOT}/{pop}/reference/records.jsonl.gz", "rt"):
        rec = json.loads(line)
        hands = {hd["h"]: hd for hd in rec["history"]["hands"]}
        for d in rec["decisions"]:
            if d["street"] != 0 or rec["lineup"][d["e"]] != "e1b_hu_sc":
                continue
            hd = hands[d["h"]]
            acts = hd["actions"][:d["k"]]
            nonfold = [a for a in acts if a[2] != "f"]
            m = len(hd["seats"])
            spot = {"pop": pop, "seed": rec["seed"], "t": rec["t"], "rot": rec["rotation"], "h": d["h"], "k": d["k"],
                    "m": m, "pos": d["pos"], "stage": d["stage"], "action": d["action"], "hero_seat": d["seat"],
                    "hole": hd["hole"][d["seat"]], "stacks": hd["stacks"], "blinds": hd["blinds"], "antes": hd["antes"],
                    "bb": hd["bb"], "button": hd["button"], "prior": acts, "why": d.get("why"),
                    "lineup": [rec["lineup"][e] for e in hd["entrants"]], "players_left": len(hd["entrants"])}
            if d["facing_allin"] and len(nonfold) == 1 and nonfold[0][2] == "r" and d["action"][0] in "cf":
                v = nonfold[0][1]
                flows = list(walk(hd))
                _k, (inv, sb, beh), _a = flows[d["k"]]
                call = min(d["to_call"], beh[d["seat"]])
                excess = max(0, max(sb) - (sb[d["seat"]] + call))
                pot = sum(inv) - excess
                eq = true_equity([hd["hole"][d["seat"]], hd["hole"][v]], [], 0, 3000, rng)
                price = call / (pot + call)
                ev_call = (eq * (pot + call) - call) / hd["bb"]
                spot.update(villain_seat=v, villain_hole=hd["hole"][v], villain_type=spot["lineup"][v], eq=round(eq, 3),
                            price=round(price, 3), ev_call_bb=round(ev_call, 2), call_bb=round(call / hd["bb"], 1))
                if d["action"][0] == "c" and ev_call < 0:
                    spot["kind"] = "A_bad_call"; out.append(spot)
                elif d["action"][0] == "f" and ev_call > 0:
                    spot["kind"] = "B_missed_call"; out.append(spot)
            elif not nonfold and d["action"][0] == "r" and len(hd["entrants"]) == 4 and d["pos"] not in ("SB",):
                spot["kind"] = "C_bubble_open"; out.append(spot)
json.dump(out, open(os.environ.get("OUT", "spots_all.json"), "w"))
from collections import Counter
print(Counter(s["kind"] for s in out), Counter((s["kind"], s["m"]) for s in out))
