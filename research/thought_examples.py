"""Render worked examples of thought records (T1), template explanations (T2 groundwork) and decision
counterfactuals from results/thought/sample_*.jsonl.gz. EXPLORATORY illustration, dev seed 436.

    python research/thought_examples.py > results/thought/examples.md
"""
import gzip
import json
import sys

sys.path.insert(0, ".")
from poker.agents.neural import load  # noqa: E402
from poker.thought import counterfactual as cf  # noqa: E402
from poker.thought import explain  # noqa: E402


def recs(name, table):
    return [json.loads(x) for x in gzip.open(f"results/thought/sample_{name}_{table}.jsonl.gz", "rt")]


def pct(x):
    return "n/a" if x is None else f"{round(100 * x)}%"


def show_cf(out):
    c = out["counterfactual"]
    if c.get("stochastic"):
        return f"depends on the random draw: low -> {c['if_draw_low']['action']}, high -> {c['if_draw_high']['action']}"
    s = f"**{c.get('action') or c.get('policy_action')}**"
    if "reason" in c:
        s += f" ({c['reason']})"
    if "action_probabilities" in c:
        s += " " + ", ".join(f"{k} {pct(v)}" for k, v in c["action_probabilities"].items())
    if "equity" in out:
        e = out["equity"]
        s += (f"; equity recorded {pct(e['recorded'])}, same range re-estimated {pct(e['recorded_range_reestimated'])}"
              f", changed range {pct(e['changed_range'])} ({e['samples']} samples, same random numbers)"
              f"; control (same range, re-estimated) -> {out['control'].get('action')}")
    return s


def e1a_block(r, title, cfs):
    o, i, e, d, rv = r["observation"], r["interpretation"], r["evaluation"], r["decision"], r["review"]
    print(f"### {title}\n")
    print(f"Hand {r['hand']['deck']}/{r['hand']['rotation']} (seed {r['hand']['seed']}), decision {r['hand']['decision']}."
          f" Betting: " + "; ".join(f"{k}: {', '.join(v) or '-'}" for k, v in o["betting"].items()) + "\n")
    print("| Stage | Recorded |\n|---|---|")
    print(f"| Observation | {o['street']}, {o['position']}, {' '.join(o['hole'])} | {' '.join(o['board']) or '-'}, "
          f"pot {o['pot_bb']}bb, to call {o['to_call_bb']}bb, {o['players_in_hand']} in hand |")
    hand = i["hand"]
    opp = "; ".join(f"{x['position']} top {pct(x.get('range_width'))} ({x['range_confidence']} conf, "
                    f"{x['stats']['hands_seen']} hands)" + (f", keep {x['postflop_keep']}" if 'postflop_keep' in x else "")
                    for x in i["opponents"] if "range_width" in x)
    print(f"| Interpretation | equity {pct(hand.get('equity'))} ({hand.get('equity_method', '-')}); ranges: {opp or '-'} |")
    rules = "; ".join(f"{x['rule']}: {'yes' if x['passed'] else 'no'}"
                      + (f" ({pct(x['eq'])} vs {pct(x['threshold'])})" if 'eq' in x and 'threshold' in x else "")
                      + (f" (draw {x['draw']:.2f} vs p {x['probability']:.2f})" if 'probability' in x else "")
                      for x in e["rules_tested"])
    print(f"| Evaluation | price {pct(e.get('required_equity'))}, fold estimate {pct(e.get('fold_estimate'))}; rules: {rules} |")
    print(f"| Decision | {d['action']}" + (f" to {d['amount_bb']}bb" if d['amount_bb'] else "") + f" ({d['reason']}) |")
    extra = ""
    if "expectation_check" in rv:
        x = rv["expectation_check"]
        extra += f"; expected fold {pct(x['expected_fold_probability'])}, {x['folded']}/{x['opponents_responding']} folded"
    for h in rv.get("hindsight_range_check", []):
        extra += f"; {h['opponent']} showed {' '.join(h['shown'])} (inside estimated range: {h['inside_estimated_range']})"
    print(f"| Review | outcome {rv['outcome_bb']}bb{extra}" + (f"; folding instead: {rv['counterfactual_fold_bb']}bb (exact)" if rv.get('counterfactual_fold_bb')
                                       is not None else "") + " |\n")
    print(f"Template explanation: _{explain.template(r)}_\n")
    for label, kw in cfs:
        try:
            print(f"- Counterfactual, {label}: {show_cf(cf.e1a(r, **kw))}")
        except cf.Unsupported as ex:
            print(f"- Counterfactual, {label}: refused: {ex}")
    print()


def ppo_block(r, title, cfs, w):
    o, i, e, d, rv = r["observation"], r["interpretation"], r["evaluation"], r["decision"], r["review"]
    f = i["features"]
    print(f"### {title}\n")
    print(f"Hand {r['hand']['deck']}/{r['hand']['rotation']}, decision {r['hand']['decision']}. Betting: "
          + "; ".join(f"{k}: {', '.join(v) or '-'}" for k, v in o["betting"].items()) + "\n")
    print("| Stage | Recorded |\n|---|---|")
    print(f"| Observation | {o['street']}, {o['position']}, {' '.join(o['hole'])} | {' '.join(o['board']) or '-'}, "
          f"pot {o['pot_bb']}bb, to call {o['to_call_bb']}bb |")
    print(f"| Interpretation | equity vs random hands {pct(f['equity_random'])}; opponents: fold-to-bet min "
          f"{pct(f['opp_fold_to_bet_min'])}, aggression mean {pct(f['opp_agg_mean'])}; last aggressor: agg "
          f"{pct(f['aggr_agg'])}, fold-to-bet {pct(f['aggr_fold_to_bet'])}, confidence {pct(f['aggr_confidence'])} |")
    print(f"| Evaluation | " + ", ".join(f"{k} {pct(v)}" for k, v in e["action_probabilities"].items())
          + f"; value {e['value_estimate_bb']}bb |")
    print(f"| Decision | {d['action']} ({d['policy_action']}, {d['selection']}) |")
    print(f"| Review | outcome {rv['outcome_bb']}bb; folding instead: {rv.get('counterfactual_fold_bb')}bb (exact) |\n")
    s = r["annotations"].get("sensitivity", [])[:3]
    print("Probe (afterwards): " + "; ".join(f"average '{x['group']}' -> P(chosen) {pct(x['p_chosen_if_average'])}"
                                             for x in s) + "\n")
    print(f"Template explanation: _{explain.template(r)}_\n")
    for label, kw in cfs:
        print(f"- Counterfactual, {label}: {show_cf(cf.neural(r, w, **kw))}")
    print()


def main():
    print("# Thought records: worked examples (EXPLORATORY, dev seed 436)\n")
    print("Every number below comes from the agent's own decision process (E1-A rules, PPO s48 network), recorded "
          "when it acted. Counterfactuals re-run the same decision code with one belief changed and the same "
          "random draw. Outcomes are luck-inclusive and are not a judgement of decision quality.\n")
    e = recs("e1a", "styles")
    post_call = next(r for r in e if r["decision"]["action"] == "call" and r["observation"]["street"] != "preflop")
    pre_call = next(r for r in e if r["decision"]["action"] == "call" and r["observation"]["street"] == "preflop")
    bluff = next(r for r in e if r["decision"]["rule_fired"] == "bluff")
    no_bluff = next(r for r in e if any(x["rule"] == "bluff" and not x["passed"] for x in r["evaluation"]["rules_tested"]))
    fold = next(r for r in e if r["decision"]["action"] == "fold" and r["observation"]["street"] != "preflop")
    print("## E1-A\n")
    q = post_call["evaluation"]["required_equity"]
    e1a_block(post_call, "Why did you call that bet? (post-flop call)",
              [("equity 10 points lower", {"eq": post_call["replay"]["est"]["eq"] - 0.10}),
               ("opponent ranges half as wide", {"widths": [w / 2 for w in post_call["replay"]["est"]["widths"]]}),
               ("opponent bluffs 30%", {"bluff_probability": 0.3})])
    e1a_block(pre_call, "Preflop call against a raise",
              [("raiser's range twice as wide", {"widths": [min(1.0, w * 2) for w in pre_call["replay"]["est"]["widths"]]}),
               ("raiser's range half as wide", {"widths": [w / 2 for w in pre_call["replay"]["est"]["widths"]]})])
    e1a_block(bluff, "Why did you bluff?", [("opponents fold 20%", {"fold_est": 0.2}),
                                             ("opponents fold 70%", {"fold_est": 0.7})])
    e1a_block(no_bluff, "Why didn't you bluff?", [("opponents fold 70%", {"fold_est": 0.7})])
    e1a_block(fold, "Why did you fold?", [("equity 15 points higher", {"eq": fold["replay"]["est"]["eq"] + 0.15}),
                                          ("opponent ranges twice as wide",
                                           {"widths": [min(1.0, w * 2) for w in fold["replay"]["est"]["widths"]]})])
    w = load("training/checkpoints/ppo_s48.npz")
    p = recs("ppo_s48", "styles")
    pcall = next(r for r in p if r["decision"]["action"] == "call" and r["observation"]["street"] != "preflop"
                 and r["interpretation"]["features"]["aggr_confidence"] > 0)
    pbluff = next(r for r in p if r["decision"]["action"] in ("bet", "raise") and r["observation"]["street"] != "preflop"
                  and r["interpretation"]["features"]["equity_random"] < 0.35)
    print("## PPO s48\n")
    ppo_block(pcall, "Why did you call that bet?",
              [("last aggressor folds to bets 80%", {"aggr_fold_to_bet": 0.8}),
               ("last aggressor very aggressive (agg 90%)", {"aggr_agg": 0.9}),
               ("equity vs random 20 points lower", {"equity_random": pcall["interpretation"]["features"]["equity_random"] - 0.2})], w)
    ppo_block(pbluff, "Why did you bet with a weak hand?",
              [("opponents never fold (fold-to-bet 5%)", {"opp_fold_to_bet_min": 0.05, "opp_fold_to_bet_mean": 0.05}),
               ("opponents fold a lot (80%)", {"opp_fold_to_bet_min": 0.8, "opp_fold_to_bet_mean": 0.8})], w)
    print("## LLM faithfulness check on invented answers\n")
    for text in ["I called because my equity was 38% and the opponent bluffs 21% of the time.",
                 "The agent did not estimate a bluff probability; it compared its equity with the price."]:
        print(f"- \"{text}\" -> {explain.check(text, post_call)}")


if __name__ == "__main__":
    main()
