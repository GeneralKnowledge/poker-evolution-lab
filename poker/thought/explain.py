"""T2 groundwork: turn a thought record into words without inventing anything.

  template(rec)              deterministic plain-English explanation, every number taken from the record
  prompt(rec, question)      messages for an LLM commentator: the record view + rules (answer only from it)
  check(text, rec)           faithfulness check of an LLM answer: numbers not in the record, and concepts the
                             agent never evaluated (e.g. "bluff probability" for E1-A)
"""
from __future__ import annotations

import json
import re

from .record import view


def _pct(x) -> str:
    return f"{round(100 * x)}%"


def template(rec: dict) -> str:
    o, i, e, d = rec["observation"], rec["interpretation"], rec["evaluation"], rec["decision"]
    lines = [f"{o['street'].capitalize()}, {o['position']}, holding {' '.join(o['hole'])}"
             + (f" on {' '.join(o['board'])}" if o["board"] else "")
             + f"; pot {o['pot_bb']}bb, {o['to_call_bb']}bb to call. Action: {d['action']}"
             + (f" to {d['amount_bb']}bb" if d.get("amount_bb") else "") + "."]
    kind = rec["agent"]["kind"]
    if kind == "e1a":
        h = i["hand"]
        if "equity" in h:
            lines.append(f"Believed equity {_pct(h['equity'])} against the estimated ranges"
                         + (f" (price {_pct(e['required_equity'])})" if e.get("required_equity") else "") + ".")
        elif "preflop_percentile" in h:
            lines.append(f"Starting hand beats {_pct(h['preflop_percentile'])} of hands.")
        for op in i["opponents"]:
            if "range_width" in op:
                lines.append(f"{op['position']} put on the top {_pct(op['range_width'])} of hands "
                             f"({op['range_source']}, {op['range_confidence']} confidence, "
                             f"{op['stats']['hands_seen']} hands seen).")
        if e.get("fold_estimate") is not None and d["action"] in ("bet", "raise", "all-in", "check"):
            lines.append(f"Expected opponents to fold to a bet {_pct(e['fold_estimate'])} of the time.")
        fired = [r for r in e["rules_tested"] if r["passed"] and r.get("kind", "action") == "action"]
        failed = [r for r in e["rules_tested"] if not r["passed"] and r.get("kind", "action") == "action"]
        for r in failed:
            if "threshold" in r and "eq" in r:
                lines.append(f"Rejected {r['rule']}: equity {_pct(r['eq'])} below its threshold "
                             f"{_pct(r['threshold'])}.")
            elif "probability" in r and r["probability"] <= 0:
                lines.append(f"Did not {r['rule']}: its {r['rule']} frequency here was 0%.")
            elif "probability" in r:
                lines.append(f"Did not {r['rule']}: random draw {r['draw']:.2f} above the "
                             f"{_pct(r['probability'])} frequency.")
        if fired:
            r = fired[-1]
            if "threshold" in r and "eq" in r:
                lines.append(f"Chose it because {r['rule']} applied: equity {_pct(r['eq'])} >= threshold "
                             f"{_pct(r['threshold'])}.")
            elif "probability" in r:
                lines.append(f"Chose it as a {r['rule']} at a {_pct(r['probability'])} frequency "
                             f"(random draw {r['draw']:.2f}).")
            else:
                lines.append(f"Rule applied: {r['rule']}.")
        else:
            lines.append(f"Reason: {d['reason']}.")
    elif kind == "neural":
        h = i["hand"]
        lines.append(f"Equity vs random hands {_pct(h['equity_vs_random_hands'])} (a reference input; the network "
                     f"has no explicit range estimate).")
        probs = sorted(e["action_probabilities"].items(), key=lambda kv: -kv[1])
        lines.append("Policy: " + ", ".join(f"{k} {_pct(v)}" for k, v in probs) + f"; chose {d['policy_action']}.")
        sens = rec["annotations"].get("sensitivity", [])
        if sens and sens[0]["delta"] < -0.05:
            lines.append(f"Probe (afterwards, not part of the decision): with average '{sens[0]['group']}' "
                         f"inputs, P({d['policy_action']}) would be {_pct(sens[0]['p_chosen_if_average'])}.")
    rv = rec.get("review")
    if rv:
        lines.append(f"Hand result: {rv['outcome_bb']}bb (outcome, not decision quality).")
    return " ".join(lines)


SYSTEM = """You explain a poker agent's decision. You receive its thought record (JSON) produced by the agent's own
decision process. Rules:
1. Use only facts in the record. Never invent estimates, probabilities, reads or considerations.
2. If asked about something the record does not contain (for example a bluff probability the agent never
   estimated), say plainly that the agent did not evaluate it.
3. Numbers under "annotations" were derived afterwards and were not used by the agent; say so if you cite them.
4. Keep outcome separate from decision quality: a lost hand does not make a decision wrong.
5. "review" happened after the hand; do not present it as something the agent knew when it acted.
6. Answer in a few plain sentences, then list the record fields you relied on."""


def prompt(rec: dict, question: str, observer: str = "self") -> list[dict]:
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": "Thought record:\n" + json.dumps(view(rec, observer), separators=(",", ":"))
             + f"\n\nQuestion: {question}"}]


_NUM = re.compile(r"(?<![\w.])(-?\d+(?:\.\d+)?)(\s*%|bb)?(?!\w)")
CONCEPTS = {  # phrase in an answer -> record path that must exist for the claim to be grounded
    "bluff probability": "evaluation.opponent_bluff_probability",
    "bluff frequency": "evaluation.opponent_bluff_probability",
    "expected value": "evaluation.expected_value_bb",
    "implied odds": "evaluation.rules_tested[].implied",
    "opponent range": "interpretation.opponents[].range_width",
    "opponent's range": "interpretation.opponents[].range_width",
}


def _numbers(obj, out: set):
    if isinstance(obj, dict):
        for v in obj.values():
            _numbers(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _numbers(v, out)
    elif isinstance(obj, bool):
        return
    elif isinstance(obj, (int, float)):
        out.add(float(obj))
    elif isinstance(obj, str):
        for m in _NUM.finditer(obj):
            out.add(float(m.group(1)))
    return out


def _has(rec: dict, path: str) -> bool:
    cur = [rec]
    for part in path.split("."):
        lst = part.endswith("[]")
        key = part[:-2] if lst else part
        nxt = []
        for c in cur:
            if isinstance(c, dict) and key in c:
                v = c[key]
                nxt.extend(v if lst and isinstance(v, list) else [v])
        cur = nxt
    return bool(cur)


def check(text: str, rec: dict, observer: str = "self") -> dict:
    """Flag numbers in `text` that match nothing in the record view (as value, percent, or bb), and concepts the
    agent never evaluated. A clean result means grounded numbers, not a correct explanation."""
    v = view(rec, observer)
    known = _numbers(v, set())
    ok = set()
    for k in known:
        ok |= {round(k, 2), round(k, 1), round(k), round(100 * k), round(100 * k, 1)}
    bad = []
    for m in _NUM.finditer(text):
        x = float(m.group(1))
        if m.group(2) is None and x in (1, 2, 3, 4, 5) and not m.group(1).count("."):
            continue  # small counts ("two opponents", list markers) are not checked
        if round(x, 2) not in ok and round(x, 1) not in ok and round(x) not in ok:
            bad.append(m.group(0).strip())
    low = text.lower()
    ungrounded = [c for c, path in CONCEPTS.items() if c in low and not _has(v, path)
                  and not re.search(rf"(not|never|no|without|didn.t|doesn.t)\b[^.]*{c}", low)]
    return {"unsupported_numbers": bad, "ungrounded_concepts": ungrounded,
            "grounded": not bad and not ungrounded}
