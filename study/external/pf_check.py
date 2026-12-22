import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gto_spot import call, solve
from collections import Counter
W = {}
def combos(i):
    r, c = i // 13, i % 13
    return 6 if r == c else (4 if r > c else 12)
for card_removal in (False, True):
    cfg = {"positions": ["SB", "BB"], "stack": 10, "posts": [0.5, 1.0], "ante": 0, "limp": False, "open_raises": [],
           "raise_mults": [], "max_raises": 1, "add_allin": True, "realization": "balanced", "card_removal": card_removal}
    built, st, secs = solve(cfg, iterations=20000, target_gap=0.0005)
    v = call("/api/preflop/node", {"path": []})
    labels = [a["label"] for a in v["actions"]]
    s = v["strategy"]; na = len(labels)
    ja = labels.index(next(l for l in labels if "ll" in l.lower() or "jam" in l.lower()))
    push = sum(s[ja * 169 + i] * combos(i) for i in range(169)) / 1326
    v2 = call("/api/preflop/node", {"path": [ja]})
    l2 = [a["label"] for a in v2["actions"]]; s2 = v2["strategy"]
    ca = next(i for i, a in enumerate(v2["actions"]) if a["kind"] != "fold")
    reach = v2["reaches_all"]
    callf = sum(s2[ca * 169 + i] * combos(i) for i in range(169)) / 1326
    mixed_sb = [i for i in range(169) if 0.02 < s[ja * 169 + i] < 0.98]
    mixed_bb = [i for i in range(169) if 0.02 < s2[ca * 169 + i] < 0.98]
    from gto_spot import RANKS
    def lab(i):
        r, c = i // 13, i % 13
        return RANKS[r] + RANKS[c] if r == c else (RANKS[r] + RANKS[c] + "s" if r > c else RANKS[c] + RANKS[r] + "o")
    print(json.dumps({"card_removal": card_removal, "labels": labels, "secs": round(secs, 1), "status": {k: st[k] for k in st if not isinstance(st[k], (list, dict))},
                      "sb_push_share": round(push, 4), "bb_call_share": round(callf, 4),
                      "sb_mixed": {lab(i): round(s[ja*169+i], 3) for i in mixed_sb}, "bb_mixed": {lab(i): round(s2[ca*169+i], 3) for i in mixed_bb},
                      "sb_fold_hands_sample": [lab(i) for i in range(169) if s[ja*169+i] < 0.02][:60],
                      "bb_call_edge": [lab(i) for i in range(169) if 0.02 < s2[ca*169+i] < 0.98 or (s2[ca*169+i] >= 0.98 and any(s2[ca*169+j] < 0.02 for j in []))]}))
