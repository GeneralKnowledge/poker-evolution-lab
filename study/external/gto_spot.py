"""Rebuild one L1.1 preflop decision as a GTOpen Preflop Lab game (ICM 50/30/20 over the players left), solve it
on the CPU through the local gto-server API, and read the hero's class at the hero's node."""
import json, sys, time, urllib.request

API = "http://127.0.0.1:3737"
RANKS = "23456789TJQKA"
NAMES = {2: ["SB", "BB"], 3: ["BTN", "SB", "BB"], 4: ["CO", "BTN", "SB", "BB"], 5: ["HJ", "CO", "BTN", "SB", "BB"],
         6: ["UTG", "HJ", "CO", "BTN", "SB", "BB"]}


def call(path, body=None, timeout=600):
    req = urllib.request.Request(API + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="GET" if body is None else "POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def class_idx(hole):
    a, b = RANKS.index(hole[0][0]), RANKS.index(hole[1][0])
    suited = hole[0][1] == hole[1][1]
    hi, lo = max(a, b), min(a, b)
    if hi == lo:
        return hi * 13 + hi
    return hi * 13 + lo if suited else lo * 13 + hi


def build_config(s, open_bb=2.5, stack_off=0.4):
    m, bb = s["m"], s["bb"]
    blinds = s["blinds"]
    sbs, bbs = blinds.index(min(x for x in blinds if x > 0)), blinds.index(max(blinds))
    order = [i for i in range(m) if i not in (sbs, bbs)] + [sbs, bbs]
    stacks = [round((s["stacks"][i] - s["antes"][i]) / bb, 3) for i in order]
    ante = max(s["antes"]) / bb
    cfg = {"positions": NAMES[m], "stack": max(stacks), "stacks": stacks, "posts": [0.0] * (m - 2) + [0.5, 1.0],
           "ante": ante, "limp": m == 2, "open_raises": [open_bb], "raise_mults": [3.0], "max_raises": 3,
           "add_allin": True, "realization": "leafnet", "leaf_net": "v4",
           "icm": {"payouts": [50, 30, 20][:m] if m > 3 else [50, 30, 20][:m], "stack_off": stack_off}}
    return cfg, order


def solve(cfg, iterations=4000, target_gap=0.005):
    built = call("/api/preflop/spot", cfg)
    call("/api/preflop/solve", {"iterations": iterations, "target_gap": target_gap})
    t0 = time.time()
    while True:
        time.sleep(2)
        st = call("/api/preflop/status")
        if st.get("state") != "running":
            return built, st, time.time() - t0


def walk_to_hero(s, order):
    """Path of action indices: every prior PokerKit action mapped onto the GTOpen menu."""
    path = []
    for (_st, seat, kind, amt) in s["prior"]:
        v = call("/api/preflop/node", {"path": path})
        acts = v["actions"]
        assert v["actor"] == order.index(seat), (v["actor"], order.index(seat), acts)
        if kind == "f":
            j = next(i for i, a in enumerate(acts) if a["kind"] == "fold")
        elif kind == "c":
            j = next(i for i, a in enumerate(acts) if a["kind"] in ("call", "check", "limp"))
        else:
            allin = (amt >= s["stacks"][seat] - s["antes"][seat])
            if allin:
                j = next(i for i, a in enumerate(acts) if a["kind"] in ("allin", "jam") or "all" in a["label"].lower())
            else:
                to = amt / s["bb"]
                j = min((i for i, a in enumerate(acts) if a["kind"] not in ("fold", "call", "check", "limp")),
                        key=lambda i: abs(acts[i]["to"] - to))
        path.append(j)
    return path


def hero_view(s, order, path):
    v = call("/api/preflop/node", {"path": path})
    assert v["actor"] == order.index(s["hero_seat"]), (v["actor"], s["hero_seat"])
    c = class_idx(s["hole"])
    na = len(v["actions"])
    strat = v.get("strategy")
    evs = call("/api/preflop/action-evs", {"path": path})["evs"]
    rows = []
    for i, a in enumerate(v["actions"]):
        rows.append({"label": a["label"], "kind": a["kind"], "to": a["to"], "range_freq": round(a["freq"], 3),
                     "hero_class_freq": None if strat is None else round(strat[i * 169 + c], 3),
                     "hero_class_ev_bb": round(evs[i][c] if isinstance(evs[i], list) else evs[i * 169 + c], 3)})
    return {"class": c, "actions": rows, "low_reach": v.get("low_reach"), "note": v.get("strategy_note")}


if __name__ == "__main__":
    spots = json.load(open(sys.argv[1]))
    out = []
    for s in spots:
        cfg, order = build_config(s)
        built, st, secs = solve(cfg)
        path = walk_to_hero(s, order)
        hv = hero_view(s, order, path)
        r = {"spot": {k: s[k] for k in ("pop", "t", "rot", "h", "k", "kind", "m", "pos", "stage", "hole", "action",
                                         "eq", "price", "ev_call_bb", "villain_hole", "villain_type") if k in s},
             "config": cfg, "solve": {"secs": round(secs, 1), "iteration": st.get("iteration"),
                                      "gap": st.get("gap", st.get("best_response_gap")), "status": {k: st[k] for k in st if k in ("state", "gaps", "gap_bb", "message")}},
             "path": path, "hero": hv}
        print(json.dumps(r), flush=True)
        out.append(r)
    json.dump(out, open(sys.argv[2], "w"), indent=1)
