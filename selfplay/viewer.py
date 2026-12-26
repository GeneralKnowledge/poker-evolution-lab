"""Tournament viewer export (P7: "replay any hand and inspect what every agent knew, believed and decided").

Writes one self-contained HTML file (no server, no network, no dependencies) holding the chosen recorded
tournaments, their pathology leads and the behavioural ground truth. Open it in any browser.

    python -m selfplay view RUN_DIR                      the tournaments with the most leads (default 12)
    python -m selfplay view RUN_DIR --t 3 --rotation 2   one tournament
    python -m selfplay view RUN_DIR --lead allin_call_weak   tournaments with that detector's leads
"""
from __future__ import annotations

import json
import os
from collections import Counter

from .detect import detect
from .record import load_records

TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "viewer.html")


def _slim(rec: dict, leads: list[dict]) -> dict:
    h = rec["history"]
    return {"seed": rec["seed"], "t": rec["t"], "rotation": rec["rotation"], "lineup": rec["lineup"],
            "names": h["names"], "seating": h["seating"], "finish": h["finish"], "payout": h["payout"],
            "config": {k: h["config"][k] for k in ("name", "entrants", "stack")},
            "hands": [{k: hd[k] for k in ("h", "level", "sb", "bb", "ante", "button", "seats", "entrants", "stacks",
                                          "antes", "blinds", "hole", "board", "actions", "payoffs", "showdown",
                                          "busted", "stage", "icm_before")} for hd in h["hands"]],
            "decisions": rec["decisions"], "truth": rec["truth"], "leads": leads}


def export(run_dir: str, out: str | None = None, t: int | None = None, rotation: int | None = None,
           lead: str | None = None, max_tournaments: int = 12) -> str:
    meta = json.load(open(os.path.join(run_dir, "run.json")))
    rep_path = os.path.join(run_dir, "report.json")
    if os.path.exists(rep_path):
        leads = json.load(open(rep_path))["leads"]
    else:
        leads = detect(load_records(run_dir))["leads"]
    by_t: dict = {}
    for ld in leads:
        if ld["scope"] == "decision":
            by_t.setdefault((ld["ref"]["t"], ld["ref"]["rotation"]), []).append(ld)
        else:
            for ex in ld.get("examples", []):
                by_t.setdefault((ex["t"], ex["rotation"]), []).append({**ld, "ref": ex, "scope": "pattern example"})
    if t is not None:
        want = {(t, r) for r in ([rotation] if rotation is not None else range(meta["config"]["entrants"]))}
    else:
        score = Counter({k: sum(1 for x in v if lead is None or x["detector"] == lead) for k, v in by_t.items()})
        want = {k for k, n in score.most_common(max_tournaments) if n > 0} or {(0, 0)}
    chosen = [_slim(rec, by_t.get((rec["t"], rec["rotation"]), []))
              for rec in load_records(run_dir) if (rec["t"], rec["rotation"]) in want]
    data = {"population": meta["population"], "seed": meta["seed"], "preset": meta["preset"],
            "blocks": meta["blocks"], "tournaments": chosen}
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    html = open(TEMPLATE).read().replace("/*__DATA__*/null", blob)
    out = out or os.path.join(run_dir, "viewer.html")
    with open(out, "w") as f:
        f.write(html)
    return out
