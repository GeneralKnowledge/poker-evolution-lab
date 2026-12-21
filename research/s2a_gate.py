"""Level 1 step 2A gate (experiments/s2a_prereg.md).

Per field: the frozen reference "e1b_hu" with situation checking OFF, and "e1b_hu_sit" with checking ON
(every decision built and compared with PokerKit). Pass needs, on every field:
  G1 zero SituationError during play (any error stops the run and fails the gate);
  G2 every decision of every stored history rebuilt by sng.situations with zero errors;
  G3 identical histories (sha256 with the agent-spec list removed) and identical payout for the two arms;
plus G4 cash 6-max identical results with checking on, and G5 overhead reported (not a gate).
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import time

import poker.environment.game as game
from research.level1_fields import FIELDS
from sng.runner import run_sng
from sng.situations import history_decisions
from poker.situation import SituationError


def sha(path):
    """sha256 of the history with each tournament's agent-spec list removed (the only intended difference)."""
    h = hashlib.sha256()
    with gzip.open(path, "rt") as f:
        for line in f:
            d = json.loads(line)
            d.pop("agents", None)
            h.update(json.dumps(d, sort_keys=True, separators=(",", ":")).encode())
    return h.hexdigest()





def _rebuild_one(line):
    h = json.loads(line)
    n = 0
    try:
        for _ in history_decisions(h):
            n += 1
    except SituationError as e:
        return n, f"t{h['t']} r{h['rotation']}: {e}"
    return n, None


def rebuild(path, workers=4):
    import multiprocessing as mp
    with gzip.open(path, "rt") as f, mp.get_context("fork").Pool(workers) as pool:
        res = pool.map(_rebuild_one, f, chunksize=50)
    return sum(n for n, _ in res), [e for _, e in res if e]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=600)
    ap.add_argument("--hist", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--allow-confirm", action="store_true")
    ap.add_argument("--resume", action="store_true", help="keep finished fields from --out (machine restarts)")
    a = ap.parse_args()
    os.makedirs(a.hist, exist_ok=True)
    out = {"seed": a.seed, "blocks": a.blocks, "fields": {}}
    if a.resume and os.path.exists(a.out):
        out = json.load(open(a.out))
        out.setdefault("resumed_after", []).append(sorted(out["fields"]))
    for f, opp in FIELDS.items():
        if f in out["fields"]:
            continue
        row = {}
        for arm, spec, check in (("ref", "e1b_hu", False), ("sit", "e1b_hu_sit", True)):
            game.CHECK_SITUATION = check  # forked workers inherit it
            hp = os.path.join(a.hist, f"{a.seed}_{f}_{arm}.jsonl.gz")
            t = time.time()
            try:
                r = run_sng([spec] + opp, a.seed, a.blocks, "standard", workers=4, histories=hp,
                            allow_confirm=a.allow_confirm)
                row[arm] = {"payout_return": r["agents"][0]["payout_return"], "sha256": sha(hp),
                            "seconds": round(time.time() - t, 1), "error": None}
            except SituationError as e:
                row[arm] = {"error": str(e), "seconds": round(time.time() - t, 1)}
        game.CHECK_SITUATION = False
        if not row["sit"]["error"]:
            n, err = rebuild(os.path.join(a.hist, f"{a.seed}_{f}_sit.jsonl.gz"))
            row["rebuilt_decisions"], row["rebuild_errors"] = n, err[:20]
        row["G1"] = row["sit"]["error"] is None
        row["G2"] = row["G1"] and not row["rebuild_errors"] and row["rebuilt_decisions"] > 0
        row["G3"] = row["G1"] and row["sit"]["sha256"] == row["ref"].get("sha256") and \
            row["sit"]["payout_return"] == row["ref"].get("payout_return")
        if row["G1"]:
            row["overhead"] = round(row["sit"]["seconds"] / row["ref"]["seconds"] - 1, 3)
        out["fields"][f] = row
        print(f, {k: row[k] for k in ("G1", "G2", "G3")}, row.get("rebuilt_decisions"), row.get("overhead"), flush=True)
        json.dump(out, open(a.out, "w"), indent=1)
    # G4: cash 6-max, checking on, identical to the reference
    from tournaments.runner import run_match
    lineup = ["station", "tight", "aggressive", "balanced", "random"]
    game.CHECK_SITUATION = False
    r0 = run_match(["e1b_hu"] + lineup, 100, a.seed, workers=4, chunk=10)
    game.CHECK_SITUATION = True
    try:
        r1 = run_match(["e1b_hu_sit"] + lineup, 100, a.seed, workers=4, chunk=10)
        # per-block results must match exactly; summary floats may differ in the last bit because
        # worker chunks are merged in completion order (e.g. allin_avg_equity 0.46986111111111111 vs ...106)
        g4 = r0["_blocks"] == r1["_blocks"] and r0["_blocks_adj"] == r1["_blocks_adj"] and \
            r0["hands"] == r1["hands"] and r0["decisions"] == r1["decisions"]
        out["cash"] = {"identical": g4, "error": None}
    except SituationError as e:
        out["cash"] = {"identical": False, "error": str(e)}
    game.CHECK_SITUATION = False
    fs = out["fields"].values()
    out["pass"] = all(r["G1"] and r["G2"] and r["G3"] for r in fs) and out["cash"]["identical"]
    print("cash", out["cash"], "PASS" if out["pass"] else "FAIL")
    json.dump(out, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
