"""Self-play reports (P7 step 6, user's measurement table): results per population, never one aggregate.

  buy-ins won / first place / finishing places   sng.runner.aggregate (block confidence intervals)
  chip EV                                        bb/100 and all-in-adjusted bb/100
  tournament equity by stage                     ICM equity gained per stage (sng.runner.summarise)
  position-adjusted performance                  bb/100 by position (PokerKit acting order names)
  results by opponent type                       net chips won from each opponent, by spec (pot-share flow)
  all-in decision quality                        all-in calls, their true equity vs actual cards, flagged share
  prediction calibration                         the agent's stated equity vs its true equity against the
                                                 cards actually held (all-in calls; binned)
  behavioural adaptation                         opponents' aggression around their recorded switches and the
                                                 agent's fold rate against them (detect.py)
  exploitability                                 adversarial populations only: what the exploiters take
  pathology leads                                detect.py, by detector and diagnosis

    python -m selfplay report RUN_DIR
"""
from __future__ import annotations

import json
import os
import random
from collections import defaultdict

from poker.evaluation.metrics import mean_ci
from poker.situation import seat_name
from poker.strategy.equity import showdown_equity
from sng.config import SNGConfig
from sng.engine import derive
from sng.runner import aggregate

from .detect import BOARD_N, detect
from .record import load_records

POS_ORDER = ("UTG", "HJ", "CO", "BTN", "SB", "BB")


def _flow(hd):
    """Chips moving from each loser to each winner in one hand, shared in proportion to the winnings."""
    pay = hd["payoffs"]
    won = sum(p for p in pay if p > 0)
    out = []
    if won <= 0:
        return out
    for i, p in enumerate(pay):
        if p < 0:
            for j, q in enumerate(pay):
                if q > 0:
                    out.append((i, j, -p * q / won))
    return out


def build(run_dir: str, calib_max: int = 3000) -> dict:
    meta = json.load(open(os.path.join(run_dir, "run.json")))
    pop = meta["population"]
    lineup, roles = pop["lineup"], pop["roles"]
    cfg = SNGConfig.from_dict(meta["config"])
    blocks = meta["block_summaries"]
    agg = aggregate(lineup, blocks, cfg)
    pos = defaultdict(lambda: [0, 0.0])  # (slot, pos) -> hands, bb
    stage_pos = defaultdict(lambda: [0, 0.0])
    vs = defaultdict(float)  # (slot, opponent spec) -> net chips in bb
    vs_t = defaultdict(lambda: defaultdict(float))  # per tournament, for intervals
    calib = []
    allin = defaultdict(lambda: {"calls": 0, "true_eq": 0.0, "price": 0.0})
    rng = random.Random(derive("p7-report/1", meta["seed"]))
    n_rec = 0

    def records():
        nonlocal n_rec
        for rec in load_records(run_dir):
            n_rec += 1
            hist = rec["history"]
            tkey = (rec["t"], rec["rotation"])
            for hd in hist["hands"]:
                m = len(hd["seats"])
                for i, e in enumerate(hd["entrants"]):
                    p = "HU_" + seat_name(i, 2) if m == 2 else seat_name(i, m)
                    b = hd["payoffs"][i] / hd["bb"]
                    pos[(e, p)][0] += 1
                    pos[(e, p)][1] += b
                    st = hd["stage"]
                    stage_pos[(e, st)][0] += 1
                    stage_pos[(e, st)][1] += b
                for i, j, c in _flow(hd):
                    ei, ej = hd["entrants"][i], hd["entrants"][j]
                    vs[(ej, ei)] += c / hd["bb"]
                    vs[(ei, ej)] -= c / hd["bb"]
                    vs_t[(ej, lineup[ei])][tkey] += c / hd["bb"]
                    vs_t[(ei, lineup[ej])][tkey] -= c / hd["bb"]
            hands = {hd["h"]: hd for hd in hist["hands"]}
            for d in rec["decisions"]:
                if not (d["facing_allin"] and d["action"][0] == "c"):
                    continue
                hd = hands[d["h"]]
                folded = {a[1] for a in hd["actions"][:d["k"]] if a[2] == "f"}
                live = [s for s in range(len(hd["seats"])) if s not in folded]
                holes = [hd["hole"][s] for s in live]
                board = hd["board"][:BOARD_N[d["street"]]]
                if len(calib) < calib_max:
                    eq_true = showdown_equity(holes, board, 300, rng)[live.index(d["seat"])]
                    w = d.get("why") or {}
                    a = allin[d["e"]]
                    a["calls"] += 1
                    a["true_eq"] += eq_true
                    a["price"] += d["pot_odds"]
                    if isinstance(w, dict) and "eq" in w:
                        calib.append((d["e"], w["eq"], eq_true))
            yield rec

    det = detect(records())
    slots = []
    for e, row in enumerate(agg["agents"]):
        r = {"slot": e, "spec": lineup[e], "role": roles[e],
             **{k: row[k] for k in ("payout_return", "payout_return_ci95", "win_rate", "win_rate_ci95", "itm_rate",
                                    "avg_finish", "bb_per_100", "bb_per_100_ci95", "allin_adj_bb_per_100",
                                    "allin_adj_bb_per_100_ci95", "finish_dist", "by_stage", "hands")}}
        r["by_position"] = {p: {"hands": pos[(e, p)][0],
                                "bb_per_100": round(100 * pos[(e, p)][1] / pos[(e, p)][0], 2) if pos[(e, p)][0] else None}
                            for p in POS_ORDER + ("HU_BTN", "HU_BB") if pos[(e, p)][0]}
        r["vs_opponent_bb_per_tournament"] = {}
        for spec in sorted(set(lineup)):
            per_t = vs_t.get((e, spec))
            if per_t is None:
                continue
            vals = [per_t.get((t, rr), 0.0) for t in range(meta["blocks"]) for rr in range(cfg.entrants)]
            m_, lo, hi = mean_ci(vals)
            r["vs_opponent_bb_per_tournament"][spec] = {"mean": round(m_, 3), "ci95": [round(lo, 3), round(hi, 3)]}
        a = allin.get(e)
        if a and a["calls"]:
            r["allin_calls"] = {"n": a["calls"], "mean_true_equity": round(a["true_eq"] / a["calls"], 3),
                                "mean_price": round(a["price"] / a["calls"], 3),
                                "flagged_allin_call_weak": sum(1 for ld in det["leads"]
                                                               if ld["detector"] == "allin_call_weak" and ld.get("entrant") == e)}
        mine = [(b, t) for s, b, t in calib if s == e]
        if mine:
            bins = defaultdict(list)
            for b, t in mine:
                bins[min(9, int(b * 10))].append((b, t))
            r["calibration"] = {"n": len(mine), "mse": round(sum((b - t) ** 2 for b, t in mine) / len(mine), 4),
                                "mean_belief": round(sum(b for b, _ in mine) / len(mine), 3),
                                "mean_true": round(sum(t for _, t in mine) / len(mine), 3),
                                "bins": {f"{k / 10:.1f}": {"n": len(v), "belief": round(sum(b for b, _ in v) / len(v), 3),
                                                           "true": round(sum(t for _, t in v) / len(v), 3)}
                                         for k, v in sorted(bins.items())}}
        slots.append(r)
    by_spec = defaultdict(list)
    for e, s in enumerate(lineup):
        by_spec[s].append(e)
    pooled = {}
    for spec, es in by_spec.items():
        vals = [sum(sum(s["payout"][e] for e in es) / len(es) for s in b) / len(b) / cfg.buy_in for b in blocks]
        m_, lo, hi = mean_ci(vals)
        pooled[spec] = {"slots": es, "payout_return": m_, "ci95": [lo, hi]}
    out = {"population": pop, "seed": meta["seed"], "seed_purpose": meta["seed_purpose"], "blocks": meta["blocks"],
           "tournaments": n_rec, "preset": meta["preset"], "hands_per_tournament": agg["hands_per_tournament"],
           "verified_logging_only": meta.get("verified_logging_only"), "slots": slots, "pooled_by_spec": pooled,
           "pathology": {k: det[k] for k in ("records", "decisions", "counts", "adaptation", "detectors_note")},
           "leads": det["leads"], "provenance": meta.get("provenance")}
    if pop["purpose"] == "adversarial":
        out["exploitability"] = {"note": "adversarial population: reported separately, never part of the benchmark",
                                 "slot0_payout_return": slots[0]["payout_return"],
                                 "slot0_payout_ci95": slots[0]["payout_return_ci95"],
                                 "taken_by_each_exploiter_bb_per_tournament":
                                     {spec: {"mean": -v["mean"], "ci95": [-v["ci95"][1], -v["ci95"][0]]}
                                      for spec, v in slots[0]["vs_opponent_bb_per_tournament"].items()
                                      if spec != lineup[0]}}
    return out


def _f(x, nd=3):
    return "n/a" if x is None else f"{x:+.{nd}f}" if isinstance(x, float) else str(x)


def markdown(rep: dict) -> str:
    pop = rep["population"]
    L = [f"# Self-play report: population `{pop['name']}` ({pop['purpose']})", "",
         f"{pop['what']}.  Seed {rep['seed']} ({rep['seed_purpose']}), {rep['blocks']} blocks x 6 seat rotations = "
         f"{rep['tournaments']} tournaments, preset `{rep['preset']}`, "
         f"{rep['hands_per_tournament']['mean']:.0f} hands per tournament. Logging-only check: "
         f"{rep['verified_logging_only']} tournaments replayed without receipts, identical.", "",
         "Seat rotation: every slot plays every seat on the same cards within a block; intervals are over blocks."
         + (" No candidate was given, so this population is identical to `mirror` (same lineup, seed and tournaments)."
            if pop["name"] == "ref5_cand" and not pop.get("candidate") else ""),
         "", "## Results by slot", "",
         "| slot | agent | role | buy-ins won (return) | 95% CI | 1st | ITM | chips bb/100 | all-in adj bb/100 |",
         "|---|---|---|---|---|---|---|---|---|"]
    for s in rep["slots"]:
        lo, hi = s["payout_return_ci95"]
        L.append(f"| {s['slot']} | `{s['spec']}` | {s['role']} | {s['payout_return']:.3f} | [{lo:.3f}, {hi:.3f}] | "
                 f"{s['win_rate']:.1%} | {s['itm_rate']:.1%} | {s['bb_per_100']:+.1f} | {s['allin_adj_bb_per_100']:+.1f} |")
    if len(rep["pooled_by_spec"]) < len(rep["slots"]):
        L += ["", "Pooled over slots with the same agent:", ""]
        for spec, v in rep["pooled_by_spec"].items():
            L.append(f"- `{spec}` (slots {v['slots']}): {v['payout_return']:.3f} [{v['ci95'][0]:.3f}, {v['ci95'][1]:.3f}]")
    s0 = rep["slots"][0]
    L += ["", f"## Slot 0 (`{s0['spec']}`) in detail", "", "### By tournament stage", "",
          "| stage | hands | chips bb/100 | ICM equity per tournament (buy-ins) |", "|---|---|---|---|"]
    for st, v in s0["by_stage"].items():
        L.append(f"| {st} | {v['hands']} | {_f(v['bb_per_100'], 1)} | {_f(v['equity_per_tournament'])} "
                 f"[{_f(v['equity_ci95'][0])}, {_f(v['equity_ci95'][1])}] |")
    L += ["", "### By position (chips)", "", "| position | hands | bb/100 |", "|---|---|---|"]
    for p, v in s0["by_position"].items():
        L.append(f"| {p} | {v['hands']} | {_f(v['bb_per_100'], 1)} |")
    L += ["", "### By opponent (net chips won from each, bb per tournament)", "", "| opponent | mean | 95% CI |", "|---|---|---|"]
    for spec, v in s0["vs_opponent_bb_per_tournament"].items():
        L.append(f"| `{spec}` | {v['mean']:+.2f} | [{v['ci95'][0]:+.2f}, {v['ci95'][1]:+.2f}] |")
    if s0.get("allin_calls"):
        a = s0["allin_calls"]
        L += ["", f"### All-in calls: {a['n']} calls, true equity against the cards actually held {a['mean_true_equity']:.3f} "
                  f"vs price {a['mean_price']:.3f}; flagged by allin_call_weak: {a['flagged_allin_call_weak']}"]
    if s0.get("calibration"):
        c = s0["calibration"]
        L += ["", f"### Prediction calibration (stated equity vs true equity at all-in calls, n={c['n']}, MSE {c['mse']})", "",
              "| stated | n | mean stated | mean true |", "|---|---|---|---|"]
        for k, v in c["bins"].items():
            L.append(f"| {k} | {v['n']} | {v['belief']:.3f} | {v['true']:.3f} |")
    if rep.get("exploitability"):
        x = rep["exploitability"]
        L += ["", "## Exploitability (adversarial population, kept out of the benchmark)", "",
              f"Slot 0 buy-ins won {x['slot0_payout_return']:.3f} [{x['slot0_payout_ci95'][0]:.3f}, "
              f"{x['slot0_payout_ci95'][1]:.3f}]. Chips each exploiter takes from slot 0 per tournament:", ""]
        for spec, v in x["taken_by_each_exploiter_bb_per_tournament"].items():
            L.append(f"- `{spec}`: {v['mean']:+.2f} [{v['ci95'][0]:+.2f}, {v['ci95'][1]:+.2f}]")
    ad = rep["pathology"]["adaptation"]
    if ad:
        L += ["", "## Behavioural adaptation (opponents with a recorded switch)", "",
              "| agent | opponent | opp raise rate before -> after | agent fold rate vs it before -> after | n facing |",
              "|---|---|---|---|---|"]
        for a in ad:
            rb = a["opp_before_r"] / a["opp_before_dec"] if a["opp_before_dec"] else 0
            ra = a["opp_after_r"] / a["opp_after_dec"] if a["opp_after_dec"] else 0
            fb = a["before_fold"] / a["before_face"] if a["before_face"] else 0
            fa = a["after_fold"] / a["after_face"] if a["after_face"] else 0
            L.append(f"| `{a['agent']}` | `{a['opponent']}` | {rb:.0%} -> {ra:.0%} | {fb:.0%} -> {fa:.0%} | "
                     f"{int(a['before_face'])} / {int(a['after_face'])} |")
    p = rep["pathology"]
    L += ["", f"## Pathology leads ({len(rep['leads'])} over {p['decisions']} decisions)", "",
          f"_{p['detectors_note']}._ Open any decision lead in the viewer by its tournament (t, rotation) and hand.", "",
          "| agent | detector | leads |", "|---|---|---|"]
    for spec, c in p["counts"].items():
        for det, n in sorted(c.items(), key=lambda x: -x[1]):
            L.append(f"| `{spec}` | {det} | {n} |")
    L += ["", "### Top leads", ""]
    for ld in rep["leads"][:25]:
        where = (f"t={ld['ref']['t']} rot={ld['ref']['rotation']} hand {ld['ref']['h']}" if ld["scope"] == "decision"
                 else f"{len(ld.get('examples', []))} examples")
        L.append(f"- **{ld['detector']}** `{ld['spec']}`: {ld['what']} ({ld['diagnosis']}; {where})")
    return "\n".join(L) + "\n"


def write(run_dir: str) -> dict:
    rep = build(run_dir)
    with open(os.path.join(run_dir, "report.json"), "w") as f:
        json.dump(rep, f, indent=1)
    with open(os.path.join(run_dir, "report.md"), "w") as f:
        f.write(markdown(rep))
    return rep
