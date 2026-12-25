"""Level 1 belief-observer validation (read only): does the generic hand-level belief predict the actual holdings
and responses of our own tournament opponents?

User review 2026-12-25 10:30Z after X3 failed: separate the inference problem from the decision problem. L1.1 plays
the tournaments unchanged (slot 0 = the current Level 1 reference); the arms only observe. Hidden cards are read from
the simulator history for scoring only.

Arms (same information: L1.1's own cards, the board, the public actions, L1.1's opponent model):
  A0  L1.1 scalar range: its preflop width + its post-flop keep (rejection on made-hand score), as L1.1 uses it
      (exact density, research/external/belief_x1x2.l11_range, 5% uniform floor)
  A1  hand-level prior without updates: L1.1's preflop width as 1,326 weights, 5% floor
  A3  generic potential-aware belief (poker/strategy/beliefs.py, the frozen X3 rule: k 8, tremble .05, rates counted
      online per opponent from finished hands and shrunk to continue .50 / raise .08 with weight 20)

Three row types:
  D  every post-flop decision of L1.1 x each live opponent: -log p(true holding) per arm, mass above the truth (PIT)
  R  every post-flop response to a bet by an opponent (fold, call, raise), in hands L1.1 was dealt: A3's predicted
     P(kind | true hand) vs the hand-blind rate predictor (the same online rates); calibration of P(continue)
  E  every post-flop bet by L1.1 with one opponent left that the opponent continued: L1.1's predicted equity vs the
     range (A0, A1 whole range; A3 whole and continuing) vs its equity against the true hand (same run-outs)

    PYTHONPATH=. python research/external/belief_l1_observer.py --seed 424 --blocks 3 --out /tmp/obs_dev.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import zlib
from collections import defaultdict
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, ".")
from poker.evaluation.metrics import mean_ci  # noqa: E402
from poker.reference import CURRENT, provenance  # noqa: E402
from poker.strategy import beliefs as B  # noqa: E402
from poker.strategy.cards import DECK  # noqa: E402
from research.external.belief_x1x2 import l11_range  # noqa: E402
from research.level1_fields import FIELDS  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive, play_tournament  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402

PRIOR_CONT, PRIOR_RAISE, PRIOR_N = 0.50, 0.08, 20.0  # = poker/agents/l1_riverbelief.py
ARMS = ("A0", "A1", "A3", "A3p")
POOLED: dict = {}  # (street, bucket) -> (continue, raise): pooled Level 1 rates fitted on the dev seed (arm A3p)


class _PreObs:
    """Just enough of an Obs for L1.1's _ranges: preflop history only, everyone live (widths only)."""

    def __init__(self, seat, n, players, history):
        self.seat, self.n_players, self.players, self.history = seat, n, players, history
        self.active = [True] * n


class Tap:
    """Wraps slot 0 (observes only)."""

    def __init__(self, inner):
        self.__dict__.update(inner=inner, hand_no=0, snaps=[], hands={},
                             resp=defaultdict(lambda: defaultdict(lambda: [0, 0, 0])))

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def __setattr__(self, k, v):
        if k in ("hand_no", "snaps", "hands", "resp"):
            self.__dict__[k] = v
        else:
            setattr(self.inner, k, v)

    def new_hand(self, seat, n):
        self.__dict__["hand_no"] += 1
        self.__dict__["seat"] = seat
        self.inner.new_hand(seat, n)

    def explain(self):
        return self.inner.explain()

    def act(self, obs):
        if obs.street > 0:
            widths, keeps = self.inner._ranges(obs)
            opp = [s for s in range(obs.n_players) if s != obs.seat and obs.active[s]]
            self.snaps.append({"hand_no": self.hand_no, "street": obs.street, "board": list(obs.board),
                               "hole": list(obs.hole), "n_hist": len(obs.history),
                               "opp": {s: (w, k) for s, w, k in zip(opp, widths, keeps)}})
        return self.inner.act(obs)

    def end_hand(self, res):
        me = self.__dict__.get("seat", 0)
        n = res.n_players
        pre = [e for e in res.history if e.street == 0]
        widths, _ = self.inner._ranges(_PreObs(me, n, res.players, pre))
        opp = [s for s in range(n) if s != me]
        rates = {s: {k: list(v) for k, v in self.resp[res.players[s]].items()} for s in opp}
        self.hands[self.hand_no] = {"seat": me, "players": list(res.players), "board": list(res.board),
                                    "history": [(e.street, e.seat, e.kind, e.amount, e.pot_before, e.to_call)
                                                for e in res.history],
                                    "pre_w": dict(zip(opp, widths)), "rates": rates}
        for e in res.history:  # same counting as RiverBeliefAgent.end_hand
            if e.street >= 1 and e.to_call > 0 and e.kind in ("f", "c", "r"):
                c = self.resp[res.players[e.seat]][(e.street, B.size_bucket(e.to_call / max(1, e.pot_before - e.to_call)))]
                c[0] += 1
                c[1] += e.kind != "f"
                c[2] += e.kind == "r"
        self.inner.end_hand(res)


def rates_of(table, st, frac, pooled=False):
    key = (st, B.size_bucket(frac))
    n, cont, rai = table.get(key, (0, 0, 0))
    pc, pr = POOLED.get(key, (PRIOR_CONT, PRIOR_RAISE)) if pooled else (PRIOR_CONT, PRIOR_RAISE)
    return (cont + PRIOR_N * pc) / (n + PRIOR_N), (rai + PRIOR_N * pr) / (n + PRIOR_N)


def responses(history, seat, upto=None):
    for i, (st, s, kind, _amt, pot, tc) in enumerate(history if upto is None else history[:upto]):
        if st >= 1 and tc > 0 and kind in ("f", "c", "r") and s == seat:
            yield i, st, kind, tc / max(1, pot - tc)


def belief(w, dead, board_full, resp, rates, pooled=False):
    b = B.prior(w, dead)
    for _i, st, kind, frac in resp:
        if kind == "f":
            continue
        cr, rr = rates_of(rates, st, frac, pooled)
        b = B.update_on_response(b, B.strength(board_full[:st + 2]), kind, cr, rr)
    return b


def eq_vec(hole, board):
    """L1.1's equity against every hole pair on this board (river exact, turn all rivers, flop 40 seeded pairs)."""
    rest = [c for c in DECK if c not in board and c not in hole]
    if len(board) == 5:
        runs = [[]]
    elif len(board) == 4:
        runs = [[c] for c in rest]
    else:
        rng = np.random.default_rng(zlib.crc32(("".join(board) + "".join(hole)).encode()))
        runs = [list(rng.choice(rest, 2, replace=False)) for _ in range(40)]
    tot = np.zeros(len(B.HOLES))
    cnt = np.zeros(len(B.HOLES))
    for run in runs:
        full = list(board) + run
        s = B.scores(full)
        mine = s[B.hidx(hole)]
        live = (s < B.BIG) & ~B.dead_mask(list(hole))
        tot[live] += np.where(s[live] > mine, 1.0, np.where(s[live] == mine, 0.5, 0.0))
        cnt[live] += 1
    return np.where(cnt > 0, tot / np.maximum(cnt, 1), 0.0)


def truth_class(hole, board):
    q = B.percentile(board)[B.hidx(hole)] if len(board) == 5 else B.strength(board)[B.hidx(hole)]
    return "strong" if q >= 0.8 else "medium" if q >= 0.5 else "weak"


def acts_later(hd, a, b):
    """True if hand-local seat a acts after seat b post-flop."""
    n = len(hd["seats"])
    btn = hd["seats"].index(hd["button"]) if hd["button"] in hd["seats"] else 0
    key = lambda s: (s - btn) % n if n == 2 else (s - btn - 1) % n  # noqa: E731  (heads-up: button acts first)
    return key(a) > key(b) if n > 2 else key(a) < key(b)


def one(job):
    spec, field, seed, t, pooled = job
    POOLED.update({tuple(json.loads(k)): tuple(v) for k, v in pooled.items()})
    cfg = PRESETS["standard"]
    n = cfg.entrants
    D, R, E = [], [], []
    for r in range(n):
        lineup = [spec] + FIELDS[field]
        agents = [make(s, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, s in enumerate(lineup)]
        tap = Tap(agents[0])
        agents[0] = tap
        h = play_tournament(agents, seating_for(r, n), cfg, seed, t, r)
        hands = {k + 1: hd for k, hd in enumerate(h["hands"])}
        base = {"field": field, "t": t, "r": r}
        for hn, rec in tap.hands.items():
            hd = hands.get(hn)
            me = rec["seat"]
            if hd is None or hd["board"][:len(rec["board"])] != rec["board"]:
                raise RuntimeError("tap and history out of step")
            hole = hd["hole"][me]
            board_full = hd["board"]
            hist = rec["history"]
            prog = {s: lineup[hd["entrants"][s]] for s in range(len(hd["entrants"]))}
            # R rows: every post-flop response to a bet by an opponent
            for s in rec["pre_w"]:
                rs = list(responses(hist, s))
                for j, (i, st, kind, frac) in enumerate(rs):
                    bd = board_full[:st + 2]
                    dead = B.dead_mask(list(hole) + bd)
                    q = B.strength(bd)
                    ti = B.hidx(hd["hole"][s])
                    row = {**base, "street": st, "kind": kind, "bucket": B.size_bucket(frac), "opp": prog[s],
                           "ip": acts_later(hd, s, me), "prior_resp": sum(1 for x in rs[:j] if x[2] != "f"),
                           "truth": truth_class(hd["hole"][s], bd), "cont": kind != "f"}
                    for tag, pooled_c in (("a3", False), ("a3p", True)):
                        b = belief(rec["pre_w"][s], dead, board_full, rs[:j], rec["rates"][s], pooled_c)
                        cr, rr = rates_of(rec["rates"][s], st, frac, pooled_c)
                        pc = B.p_continue(b, q, cr)
                        pr = np.minimum(B.p_continue(b, q, rr), pc) if rr > 0.002 else np.zeros_like(b)
                        P = {"f": 1 - pc[ti], "c": pc[ti] - pr[ti], "r": pr[ti]}
                        P = {k: 0.95 * v + 0.05 / 3 for k, v in P.items()}  # same tremble as the update
                        base_p = {"f": 1 - cr, "c": cr - rr, "r": rr}
                        bt = "base" if tag == "a3" else "basep"
                        row["ll_" + tag] = -math.log(max(P[kind], 1e-12))
                        row["ll_" + bt] = -math.log(max(base_p[kind], 1e-12))
                        row["pcont_" + tag] = round(float(P["c"] + P["r"]), 4)
                        row["pcont_" + bt] = round(cr, 4)
                    R.append(row)
            # D rows and E rows at L1.1's decisions
            for sn in (x for x in tap.snaps if x["hand_no"] == hn):
                bd = sn["board"]
                dead = B.dead_mask(sn["hole"] + bd)
                ev = None
                for s, (w, keep) in sn["opp"].items():
                    ti = B.hidx(hd["hole"][s])
                    rs = list(responses(hist, s, sn["n_hist"]))
                    dens = {"A0": l11_range(w, keep, bd, dead), "A1": B.prior(rec["pre_w"].get(s, w), dead),
                            "A3": belief(rec["pre_w"].get(s, w), dead, board_full, rs, rec["rates"][s]),
                            "A3p": belief(rec["pre_w"].get(s, w), dead, board_full, rs, rec["rates"][s], True)}
                    row = {**base, "street": sn["street"], "opp": prog[s], "n_opp": len(sn["opp"]), "ip": acts_later(hd, s, me),
                           "calls": sum(1 for x in rs if x[2] == "c"), "raises": sum(1 for x in rs if x[2] == "r"),
                           "truth": truth_class(hd["hole"][s], bd)}
                    for a, p in dens.items():
                        p = p / p.sum()
                        row["ll_" + a] = -math.log(max(p[ti], 1e-12))
                        row["pit_" + a] = round(float(p[p > p[ti]].sum() + 0.5 * p[p == p[ti]].sum()), 4)
                    D.append(row)
                    # E: L1.1 bets next in this decision, one opponent, and that opponent continues
                    if len(sn["opp"]) == 1:
                        nxt = hist[sn["n_hist"]] if sn["n_hist"] < len(hist) else None
                        if nxt and nxt[1] == me and nxt[2] == "r":
                            later = [x for x in hist[sn["n_hist"] + 1:] if x[1] == s and x[0] == sn["street"]]
                            if later and later[0][2] in ("c", "r"):
                                ev = eq_vec(sn["hole"], bd) if ev is None else ev
                                o = later[0]
                                cr, _ = rates_of(rec["rates"][s], sn["street"], o[5] / max(1, o[4] - o[5]))
                                wc = dens["A3"] * B.p_continue(dens["A3"], B.strength(bd), cr)
                                crp, _ = rates_of(rec["rates"][s], sn["street"], o[5] / max(1, o[4] - o[5]), True)
                                wcp = dens["A3p"] * B.p_continue(dens["A3p"], B.strength(bd), crp)
                                E.append({**base, "street": sn["street"], "opp": prog[s], "resp": later[0][2],
                                          "actual": round(float(ev[ti]), 4),
                                          "A0": round(float((dens["A0"] * ev).sum() / dens["A0"].sum()), 4),
                                          "A1": round(float((dens["A1"] * ev).sum() / dens["A1"].sum()), 4),
                                          "A3_all": round(float((dens["A3"] * ev).sum() / dens["A3"].sum()), 4),
                                          "A3_cont": round(float((wc * ev).sum() / max(wc.sum(), 1e-12)), 4),
                                          "A3p_all": round(float((dens["A3p"] * ev).sum() / dens["A3p"].sum()), 4),
                                          "A3p_cont": round(float((wcp * ev).sum() / max(wcp.sum(), 1e-12)), 4)})
    return D, R, E


def ci_blocks(rows, f):
    blk = defaultdict(list)
    for x in rows:
        blk[(x["field"], x["t"])].append(f(x))
    if len(blk) < 2:
        return {"mean": None, "ci95": None, "n": len(rows)}
    m, lo, hi = mean_ci([sum(v) / len(v) for v in blk.values()])
    return {"mean": round(m, 4), "ci95": [round(lo, 4), round(hi, 4)], "n": len(rows)}


def d_table(rows):
    out = {"n": len(rows)}
    for a in ARMS:
        out["ll_" + a] = round(float(np.mean([x["ll_" + a] for x in rows])), 4) if rows else None
        out["pit_" + a] = round(float(np.mean([x["pit_" + a] for x in rows])), 4) if rows else None
    out["A3_minus_A0"] = ci_blocks(rows, lambda x: x["ll_A3"] - x["ll_A0"])
    out["A3_minus_A1"] = ci_blocks(rows, lambda x: x["ll_A3"] - x["ll_A1"])
    out["A1_minus_A0"] = ci_blocks(rows, lambda x: x["ll_A1"] - x["ll_A0"])
    out["A3p_minus_A0"] = ci_blocks(rows, lambda x: x["ll_A3p"] - x["ll_A0"])
    out["A3p_minus_A3"] = ci_blocks(rows, lambda x: x["ll_A3p"] - x["ll_A3"])
    return out


def group(rows, key, fn):
    g = defaultdict(list)
    for x in rows:
        g[key(x)].append(x)
    return {str(k): fn(v) for k, v in sorted(g.items(), key=lambda kv: str(kv[0]))}


def r_table(rows):
    out = {"n": len(rows), "A3_minus_base": ci_blocks(rows, lambda x: x["ll_a3"] - x["ll_base"]),
           "A3p_minus_basep": ci_blocks(rows, lambda x: x["ll_a3p"] - x["ll_basep"]),
           "basep_minus_base": ci_blocks(rows, lambda x: x["ll_basep"] - x["ll_base"])}
    for k in ("ll_a3", "ll_base", "ll_a3p", "ll_basep"):
        out[k] = round(float(np.mean([x[k] for x in rows])), 4) if rows else None
    return out


def calib(rows, key="pcont_a3"):
    bins = [0, .2, .4, .6, .8, 1.01]
    out = {}
    for lo, hi in zip(bins, bins[1:]):
        sub = [x for x in rows if lo <= x[key] < hi]
        if sub:
            out[f"{lo:.1f}-{min(hi, 1):.1f}"] = {"n": len(sub), "pred": round(float(np.mean([x[key] for x in sub])), 3),
                                                 "actual": round(float(np.mean([x["cont"] for x in sub])), 3)}
    return out


def e_table(rows):
    out = {"n": len(rows), "actual": round(float(np.mean([x["actual"] for x in rows])), 4) if rows else None}
    for a in ("A0", "A1", "A3_all", "A3_cont", "A3p_all", "A3p_cont"):
        out[a] = round(float(np.mean([x[a] for x in rows])), 4) if rows else None
        out[a + "_bias"] = ci_blocks(rows, lambda x, a=a: x[a] - x["actual"])
    return out


def state(x):
    return "raised" if x["raises"] else f"calls{min(x['calls'], 2)}"


def summarise(D, R, E):
    return {
        "D": {"all": d_table(D), "by_state": group(D, state, d_table), "by_field": group(D, lambda x: x["field"], d_table),
              "by_opp": group(D, lambda x: x["opp"], d_table), "by_street": group(D, lambda x: x["street"], d_table),
              "by_truth": group(D, lambda x: x["truth"], d_table), "by_heads_up": group(D, lambda x: x["n_opp"] == 1, d_table),
              "by_opp_in_position": group(D, lambda x: x["ip"], d_table),
              "by_opp_truth_after_calls": group([x for x in D if x["calls"] >= 1 and not x["raises"]],
                                                lambda x: (x["opp"], x["truth"]), d_table)},
        "R": {"all": r_table(R), "by_kind": group(R, lambda x: x["kind"], r_table),
              "by_field": group(R, lambda x: x["field"], r_table), "by_opp": group(R, lambda x: x["opp"], r_table),
              "by_street": group(R, lambda x: x["street"], r_table), "by_bucket": group(R, lambda x: x["bucket"], r_table),
              "by_opp_in_position": group(R, lambda x: x["ip"], r_table),
              "calibration_a3": calib(R), "calibration_base": calib(R, "pcont_base"),
              "calibration_a3p": calib(R, "pcont_a3p"), "calibration_basep": calib(R, "pcont_basep"),
              "calibration_a3_by_field": group(R, lambda x: x["field"], calib),
              "weak_truth_continue_by_opp": group([x for x in R if x["truth"] == "weak"], lambda x: x["opp"],
                                                  lambda v: {"n": len(v), "pcont_a3": round(float(np.mean([x["pcont_a3"] for x in v])), 3),
                                                             "pcont_a3p": round(float(np.mean([x["pcont_a3p"] for x in v])), 3),
                                                             "pcont_base": round(float(np.mean([x["pcont_base"] for x in v])), 3),
                                                             "actual": round(float(np.mean([x["cont"] for x in v])), 3)})},
        "E": {"all": e_table(E), "by_street": group(E, lambda x: x["street"], e_table),
              "by_field": group(E, lambda x: x["field"], e_table), "by_opp": group(E, lambda x: x["opp"], e_table)},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=3)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--confirm", action="store_true")
    ap.add_argument("--rows", help="optional .jsonl.gz path for all rows")
    ap.add_argument("--pooled", help="pooled rates json for arm A3p (fitted on the dev seed)")
    ap.add_argument("--fit-pooled", help="write pooled (street, bucket) continue/raise rates from this run's responses")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    if a.confirm:
        assert 9930 <= a.seed <= 9934, "this thread's confirm seeds"
        if provenance(CURRENT)["dirty"]:
            raise SystemExit("confirmation runs need a clean checkout")
    else:
        check_seed(a.seed)
    pooled = json.load(open(a.pooled))["rates"] if a.pooled else {}
    jobs = [(CURRENT, f, a.seed, t, pooled) for f in FIELDS for t in range(a.blocks)]
    D, R, E = [], [], []
    with Pool(a.workers) as p:
        for d, r, e in p.imap_unordered(one, jobs):
            D += d
            R += r
            E += e
    if a.fit_pooled:
        g = defaultdict(lambda: [0, 0, 0])
        for x in R:
            c = g[(x["street"], x["bucket"])]
            c[0] += 1
            c[1] += x["cont"]
            c[2] += x["kind"] == "r"
        json.dump({"seed": a.seed, "blocks": a.blocks, "n": {json.dumps(list(k)): v[0] for k, v in g.items()},
                   "rates": {json.dumps(list(k)): [round(v[1] / v[0], 4), round(v[2] / v[0], 4)] for k, v in g.items()}},
                  open(a.fit_pooled, "w"), indent=1)
    res = {"seed": a.seed, "pooled": pooled, "blocks": a.blocks, "spec": CURRENT, "provenance": provenance(CURRENT),
           "note": "D: -log p(true holding) nats (lower better), PIT = mass above truth; R: action log loss of the "
                   "response vs hand-blind rates; E: predicted equity minus equity vs the true hand",
           **summarise(D, R, E)}
    if a.rows:
        import gzip
        with gzip.open(a.rows, "wt") as f:
            for kind, rows in (("D", D), ("R", R), ("E", E)):
                for x in rows:
                    f.write(json.dumps({"type": kind, **x}) + "\n")
    print(json.dumps({"D": res["D"]["all"], "D_state": res["D"]["by_state"], "R": res["R"]["all"],
                      "E": res["E"]["all"]}, indent=1))
    json.dump(res, open(a.out, "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
