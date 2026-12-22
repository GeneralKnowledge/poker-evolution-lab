"""Cross-check: our HU push/fold CFR+ (cfr-hu-pushfold branch) vs GTOpen 1.64.1 (card removal on, chip EV).
Both strategies are scored by OUR exact push/fold exploitability, per stack."""
import json, os, sys
import numpy as np
sys.path.insert(0, os.environ.get("PEL_CFR", ".")); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from poker.cfr.pushfold import PushFold, classes, weights, equity_matrix, range_share
from gto_spot import call, solve, RANKS

def lab(i):
    r, c = i // 13, i % 13
    return RANKS[r] + RANKS[c] if r == c else (RANKS[r] + RANKS[c] + "s" if r > c else RANKS[c] + RANKS[r] + "o")

CL = classes(); W = weights()
E = equity_matrix(cache=os.path.join(os.environ.get("PEL_CFR", "."), "results/cfr/pushfold_equity_5000.json"))
out = {}
for S in (5, 8, 10, 15, 20):
    cfg = {"positions": ["SB", "BB"], "stack": S, "posts": [0.5, 1.0], "ante": 0, "limp": False, "open_raises": [],
           "raise_mults": [], "max_raises": 1, "add_allin": True, "realization": "balanced", "card_removal": True}
    solve(cfg, iterations=20000, target_gap=0.0002)
    v = call("/api/preflop/node", {"path": []}); s = v["strategy"]
    ja = next(i for i, a in enumerate(v["actions"]) if a["kind"] != "fold")
    v2 = call("/api/preflop/node", {"path": [ja]}); s2 = v2["strategy"]
    ca = next(i for i, a in enumerate(v2["actions"]) if a["kind"] != "fold")
    g = {lab(i): (s[ja * 169 + i], s2[ca * 169 + i]) for i in range(169)}
    pg = np.array([g[c][0] for c in CL]); qg = np.array([g[c][1] for c in CL])
    pf = PushFold(S, E, W); p, q, curve = pf.solve(3000)
    dp = np.abs(p - pg); dq = np.abs(q - qg)
    out[S] = {"ours_push": range_share(p, W), "gto_push": range_share(pg, W), "ours_call": range_share(q, W),
              "gto_call": range_share(qg, W), "ours_exploit_bb": pf.exploitability(p, q),
              "gtopen_strategy_exploit_in_our_model_bb": pf.exploitability(pg, qg),
              "classes_push_diff_gt_0.5": [CL[i] for i in np.where(dp > 0.5)[0]],
              "classes_call_diff_gt_0.5": [CL[i] for i in np.where(dq > 0.5)[0]],
              "mean_abs_diff_push": float(dp.mean()), "mean_abs_diff_call": float(dq.mean())}
    print(S, json.dumps(out[S]), flush=True)
json.dump(out, open("study/external/results/pf_cross.json", "w"), indent=1)
