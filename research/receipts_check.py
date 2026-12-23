"""Decision receipts check (M0 "auditable"): receipts are logging only, complete, matched to the history and
reproducible.

For each field and tournament (seed, block t, rotation r), slot 0 plays as SPEC and as receipt:SPEC on the same
cards. Checks:
  R1 identical   the history digest is the same with and without receipts (logging only)
  R2 complete    one receipt per decision of entrant 0, in the history's order
  R3 matched     each receipt's action equals the history's action, and its street / to_call / pot equal the
                 situation rebuilt from the history (sng.situations, verified against PokerKit)
  R4 reproducible a second receipted run gives byte-identical receipts
  R5 explained   every receipt carries a reason ("why") from the agent

    PYTHONPATH=. python research/receipts_check.py --spec e1b_hu --seed 47 --blocks 20 \
        --receipts /home/user/dis/receipts_47 --out results/receipts_check_47.json
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
from multiprocessing import Pool

sys.path.insert(0, ".")
from research.level1_fields import FIELDS  # noqa: E402
from poker.reference import CURRENT  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive, digest, play_tournament  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from sng.situations import history_decisions  # noqa: E402
from tournaments.opponents import make  # noqa: E402


def one(job):
    spec, field, seed, t = job
    cfg = PRESETS["standard"]
    n = cfg.entrants
    lineup = [spec] + FIELDS[field]
    out = {"tournaments": 0, "decisions": 0, "R1": 0, "R2": 0, "R3": 0, "R4": 0, "R5": 0, "examples": []}
    dumps = []
    for r in range(n):
        def agents(first):
            return [make(first if e == 0 else s, derive("sng-agent/1", seed, t, r, e) % (2**31))
                    for e, s in enumerate(lineup)]
        plain = play_tournament(agents(spec), seating_for(r, n), cfg, seed, t, r)
        a1 = agents(f"receipt:{spec}")
        h1 = play_tournament(a1, seating_for(r, n), cfg, seed, t, r)
        a2 = agents(f"receipt:{spec}")
        play_tournament(a2, seating_for(r, n), cfg, seed, t, r)
        out["tournaments"] += 1
        ok1 = digest(plain) == digest(h1)
        rec = a1[0].receipts
        hands = {hd["h"]: hd for hd in h1["hands"]}
        mine = [(h, k, sit) for h, k, e, _o, sit in history_decisions(h1) if e == 0]
        ok2 = len(mine) == len(rec)
        ok3 = ok2
        if ok2:
            for (h, k, sit), rc in zip(mine, rec):
                _st, _seat, kind, amt = hands[h]["actions"][k]
                if rc["action"]["kind"] != kind or (kind == "r" and rc["action"]["amount"] != amt) or \
                        rc["situation"].get("street") != sit.street or rc["situation"].get("to_call") != sit.to_call or \
                        rc["situation"].get("pot") != sit.pot:
                    ok3 = False
                    if len(out["examples"]) < 3:
                        out["examples"].append({"t": t, "r": r, "h": h, "k": k, "receipt": rc,
                                                "history": [kind, amt, sit.street, sit.to_call, sit.pot]})
                    break
        ok4 = a1[0].dump() == a2[0].dump()
        ok5 = all(rc["why"] and rc["why"].get("why") for rc in rec)
        out["decisions"] += len(rec)
        for key, ok in (("R1", ok1), ("R2", ok2), ("R3", ok3), ("R4", ok4), ("R5", ok5)):
            out[key] += ok
        dumps.append((t, r, a1[0].dump()))
    return field, t, out, dumps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default=CURRENT)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=20)
    ap.add_argument("--fields", nargs="+", default=list(FIELDS))
    ap.add_argument("--receipts", help="directory: receipts as gzipped JSON lines, one file per field")
    ap.add_argument("--out")
    a = ap.parse_args()
    check_seed(a.seed)
    jobs = [(a.spec, f, a.seed, t) for f in a.fields for t in range(a.blocks)]
    tot = {}
    files = {}
    if a.receipts:
        os.makedirs(a.receipts, exist_ok=True)
    with Pool(4) as p:
        for field, t, out, dumps in p.imap(one, jobs):
            row = tot.setdefault(field, {"tournaments": 0, "decisions": 0, "R1": 0, "R2": 0, "R3": 0, "R4": 0,
                                         "R5": 0, "examples": []})
            for k in ("tournaments", "decisions", "R1", "R2", "R3", "R4", "R5"):
                row[k] += out[k]
            row["examples"] += out["examples"][:3 - len(row["examples"])]
            if a.receipts:
                fh = files.get(field) or files.setdefault(
                    field, gzip.open(os.path.join(a.receipts, f"{a.seed}_{field}_{a.spec}.receipts.jsonl.gz"), "wt"))
                for tt, r, d in dumps:
                    fh.write(json.dumps({"t": tt, "rotation": r, "receipts": d.split("\n") if d else []}) + "\n")
    for fh in files.values():
        fh.close()
    allf = {k: sum(v[k] for v in tot.values()) for k in ("tournaments", "decisions", "R1", "R2", "R3", "R4", "R5")}
    res = {"spec": a.spec, "seed": a.seed, "blocks": a.blocks, "fields": tot, "total": allf,
           "pass": all(allf[k] == allf["tournaments"] for k in ("R1", "R2", "R3", "R4", "R5"))}
    print(json.dumps(allf), "PASS" if res["pass"] else "FAIL")
    if a.out:
        json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
