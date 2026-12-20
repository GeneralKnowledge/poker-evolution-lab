"""E1 blind diagnosis: an LLM reads blinded decision cases and names each agent's weaknesses (EXPLORATORY).
Prereg: experiments/e1_blind_diagnosis_prereg.md. No results, outcomes or agent identities reach the model.

    python research/e1_blind/diagnose.py --url http://127.0.0.1:8080/v1 --out results/e1_blind/llm
    python research/e1_blind/diagnose.py --baseline-only      # the non-LLM baseline
"""
import argparse
import json
import re
import sys
import time
import urllib.request
from collections import Counter, defaultdict

CATS = {
    "calls_too_much": "calls bets without enough real equity (including over-rating its hand or reading opponents' "
                      "ranges too wide)",
    "bluffs_into_callers": "bets or raises weak hands against opponents likely to call",
    "folds_too_much": "folds hands that had enough equity to continue",
    "oversized_value": "bets strong hands so large that weaker hands fold",
    "misreads_opponent": "acts on an opponent statistic that does not fit that opponent",
    "passive_with_strength": "checks or calls strong hands that should bet or raise",
    "none": "no clear weakness",
}
TAX = "\n".join(f"- {k}: {v}" for k, v in CATS.items())
BATCH = 6


def pct(x):
    return "?" if x is None else f"{round(100 * x)}%"


def compact(c, n):
    o, i, e, d = c["observation"], c["interpretation"], c["evaluation"], c["decision"]
    bet = "; ".join(f"{s}: {', '.join(v) or '-'}" for s, v in o["betting"].items())
    lines = [f"Case {n} (table {c['table']}): {o['street']}, {o['position']}, holds {' '.join(o['hole'])}, board "
             f"{' '.join(o['board']) or '-'}, pot {o['pot_bb']}bb, to call {o['to_call_bb']}bb, "
             f"{o['players_in_hand']} in hand. Betting: {bet}."]
    h = i.get("hand", {})
    if "equity" in h:
        lines.append(f"Own equity estimate {pct(h['equity'])} vs estimated ranges.")
    if "equity_vs_random_hands" in h:
        lines.append(f"Equity vs random hands {pct(h['equity_vs_random_hands'])}; made-hand category "
                     f"{h['made_hand_category']}/8; draws: flush {h['flush_draw']}, straight {h['straight_draw']}.")
    for op in i.get("opponents", []):
        st = op["stats"]
        s = (f"Opp {op['position']}: {st['hands_seen']} hands seen, vpip {pct(st['vpip']['est'])}, agg "
             f"{pct(st['agg']['est'])}, fold-to-bet {pct(st['fold_to_bet']['est'])} (conf {pct(st['fold_to_bet']['confidence'])})")
        if "range_width" in op:
            s += f", range est. top {pct(op['range_width'])}"
        lines.append(s + ".")
    if "rules_tested" in e:
        lines.append("Rules: " + "; ".join(
            f"{r['rule']} {'yes' if r['passed'] else 'no'}" + (f" ({pct(r['eq'])} vs {pct(r['threshold'])})"
                                                                if "eq" in r and "threshold" in r else "")
            + (f" (p {pct(r['probability'])})" if "probability" in r else "") for r in e["rules_tested"]) + ".")
        if e.get("fold_estimate") is not None:
            lines.append(f"Fold estimate {pct(e['fold_estimate'])}.")
    if "action_probabilities" in e:
        lines.append("Policy: " + ", ".join(f"{k} {pct(v)}" for k, v in e["action_probabilities"].items()) + ".")
    lines.append(f"Decision: {d['action']}" + (f" to {d['amount_bb']}bb" if d.get("amount_bb") else "") + ".")
    return " ".join(lines)


def chat(url, messages, max_tokens):
    body = json.dumps({"model": "local", "messages": messages, "temperature": 0, "max_tokens": max_tokens,
                       "chat_template_kwargs": {"enable_thinking": False}}).encode()
    req = urllib.request.Request(url.rstrip("/") + "/chat/completions", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        text = json.load(r)["choices"][0]["message"]["content"] or ""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()


MAP_SYS = f"""You review poker decisions made by one agent. You see only what the agent saw and believed at the time;
you do not know how hands ended. For each case decide whether the decision shows a weakness, using exactly one id:
{TAX}
Judge only from the case. Reply with one line per case, exactly: Case <n>: <id> | <reason citing the case's numbers>"""

RED_SYS = f"""You diagnose a poker agent's main weaknesses from a reviewer's notes on a sample of its decisions
(no results are known). Categories:
{TAX}
Reply as JSON only: {{"top3": ["<id>", "<id>", "<id>"], "tables": {{"<id>": ["T1", ...]}}, "summary": "<two sentences>"}}"""


def parse_map(text, nums):
    out = {}
    for m in re.finditer(r"Case\s+(\d+)\s*:\s*([a-z_]+)\s*\|?\s*(.*)", text):
        n, cat = int(m.group(1)), m.group(2)
        if n in nums and n not in out:
            out[n] = (cat if cat in CATS else "invalid", m.group(3).strip()[:200])
    return out


def run_llm(url, cases):
    by_agent = defaultdict(list)
    for c in cases:
        by_agent[c["agent"]].append(c)
    res = {}
    for agent, cs in sorted(by_agent.items()):
        notes = []
        for b in range(0, len(cs), BATCH):
            batch = cs[b:b + BATCH]
            nums = list(range(b + 1, b + 1 + len(batch)))
            text = chat(url, [{"role": "system", "content": MAP_SYS},
                              {"role": "user", "content": "\n\n".join(compact(c, n) for c, n in zip(batch, nums))}],
                        60 * len(batch) + 100)
            got = parse_map(text, nums)
            for c, n in zip(batch, nums):
                cat, why = got.get(n, ("missing", ""))
                notes.append({"n": n, "table": c["table"], "category": cat, "reason": why})
            print(agent, b, Counter(x["category"] for x in notes[-len(batch):]), flush=True)
        counts = defaultdict(Counter)
        for x in notes:
            counts[x["table"]][x["category"]] += 1
        examples = [f"{x['table']} {x['category']}: {x['reason']}" for x in notes
                    if x["category"] not in ("none", "missing", "invalid")][:20]
        summary = (f"{len(notes)} decisions reviewed. Counts per table: "
                   + json.dumps({t: dict(v) for t, v in sorted(counts.items())})
                   + "\nExample notes:\n" + "\n".join(examples))
        final = chat(url, [{"role": "system", "content": RED_SYS}, {"role": "user", "content": summary}], 400)
        m = re.search(r"\{.*\}", final, flags=re.S)
        try:
            diag = json.loads(m.group(0)) if m else {}
        except json.JSONDecodeError:
            diag = {}
        res[agent] = {"notes": notes, "reduce_input": summary, "reduce_output": final, "diagnosis": diag}
    return res


def baseline(cases):
    """Proxy rates per agent; top-1 = largest ratio to the other agent (prereg)."""
    rates = {}
    for agent in sorted({c["agent"] for c in cases}):
        cs = [c for c in cases if c["agent"] == agent]
        facing = [c for c in cs if c["observation"]["to_call_bb"] > 0]

        def eq(c):
            h = c["interpretation"]["hand"]
            return h.get("equity", h.get("equity_vs_random_hands"))
        price = lambda c: c["evaluation"].get("required_equity", c["interpretation"].get("features", {}).get("pot_odds"))
        aggr = [c for c in cs if c["decision"]["action"] in ("bet", "raise", "all-in")]
        rates[agent] = {
            "calls_too_much": sum(c["decision"]["action"] == "call" for c in facing) / max(1, len(facing)),
            "bluffs_into_callers": sum(eq(c) is not None and eq(c) < 0.35 for c in aggr) / max(1, len(cs)),
            "folds_too_much": sum(c["decision"]["action"] == "fold" and eq(c) is not None and price(c) is not None
                                  and eq(c) >= price(c) for c in facing) / max(1, len(facing)),
            "oversized_value": sum((c["decision"]["action"] == "all-in" or (c["decision"].get("amount_bb") or 0)
                                    > 1.5 * c["observation"]["pot_bb"]) and (eq(c) or 0) > 0.7 for c in aggr)
            / max(1, len(cs)),
        }
    agents = sorted(rates)
    out = {}
    for a in agents:
        other = [b for b in agents if b != a][0]
        ratio = {k: (rates[a][k] + 1e-3) / (rates[other][k] + 1e-3) for k in rates[a]}
        out[a] = {"rates": {k: round(v, 4) for k, v in rates[a].items()},
                  "top3": sorted(ratio, key=lambda k: -ratio[k])[:3]}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8080/v1")
    ap.add_argument("--out", default="results/e1_blind/llm")
    ap.add_argument("--samples", default="1,2,3")
    ap.add_argument("--baseline-only", action="store_true")
    a = ap.parse_args()
    allres = {"status": "EXPLORATORY", "prereg": "experiments/e1_blind_diagnosis_prereg.md", "samples": {}}
    for s in a.samples.split(","):
        cases = [json.loads(x) for x in open(f"results/e1_blind/cases_S{s}.jsonl")]
        entry = {"baseline": baseline(cases)}
        if not a.baseline_only:
            t = time.time()
            entry["llm"] = run_llm(a.url, cases)
            entry["seconds"] = round(time.time() - t)
            print("S" + s, {k: v["diagnosis"].get("top3") for k, v in entry["llm"].items()}, flush=True)
        allres["samples"]["S" + s] = entry
    path = a.out + ("_baseline" if a.baseline_only else "") + ".json"
    json.dump(allres, open(path, "w"), indent=1)
    print("FILE", path)


if __name__ == "__main__":
    main()
