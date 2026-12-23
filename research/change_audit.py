"""Change detection audit (milestone 4, before any v2 design). Exploratory, dev seeds only.

User's five questions (22 Dec 13:29), answered on the same games:
  1. what counts as a change   controlled changers of five kinds: big style shift (tight <-> aggressive), small
                                style shift (tight <-> positional, bluffer <-> adaptive), a trait switched on
                                (persistent), a temporary 30-hand style episode, a gradual 120-hand drift; plus a
                                stationary tilt-prone player (temporary STATES, which are not a change of player)
  2. what can be detected       detection and delay by kind, onset (hand 30 / 80 / 150 / 250) and detector;
                                ORACLE ceiling = knowing the change point, is the before/after difference even
                                significant within 30 / 60 hands?
  3. what creates false alarms  each changer has a stationary twin (same start, never changes): alarms per 100
                                hands by stage, stack depth and players left, and near blind-level changes
  4. how much evidence          delay distributions, alarms per player-SNG, first SNG vs later SNGs
  5. which evidence works       public actions only vs context-conditioned public actions vs showdown-assisted
                                vs full information (own cards, from a scoring-only tap: a ceiling, not a detector)

Detectors (no new design, only the existing one and simple conditioned alternatives):
  D0 never alarms
  D1 existing ChangeDetector (recent 15 vs older, two-proportion z) on vpip, pfr, fold to a post-flop bet,
     post-flop aggression; threshold swept
  D2 the same window test on residuals x - e(context), e fitted on stationary players of a separate dev seed
     (stage x stack band x players left)
  D2s D2 plus a showdown stat (shown hand outside the top 40% pre-flop)
  D3 full information: vpip residual given the hand's pre-flop percentile decile and context (ceiling)

    PYTHONPATH=. python research/change_audit.py collect --seed 92 --groups 200 --out /tmp/ca_92.json
    PYTHONPATH=. python research/change_audit.py analyse --fit /tmp/ca_92.json --input /tmp/ca_93.json --out results/change_audit_93.json
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import defaultdict, deque
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.agents import archetypes as AR  # noqa: E402
from poker.agents.base import Agent  # noqa: E402
from poker.agents.genome import STARTING_STYLES, to_params  # noqa: E402
from poker.agents.scenario_pop import pct  # noqa: E402
from poker.reads.change import ChangeDetector  # noqa: E402
from research import trait_v2 as TV  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive, play_tournament  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402

SESSIONS = 5
KINDS = ("style_big", "style_small", "trait_on", "temporary", "drift")
ONSETS = (30, 80, 150, 250)
BIG = (("tight", "aggressive"), ("aggressive", "tight"))
SMALL = (("tight", "positional"), ("positional", "tight"), ("bluffer", "adaptive"), ("adaptive", "bluffer"))
GATED = ("ace_attachment", "concealment", "fear", "overconfidence", "tilt")
STATS = ("vp", "pfr", "ftb", "agg")


class Changer(TV.Mix):
    """Mix player with a scheduled change. truth: list of (hand, label); hand = the player's own hand count."""

    def setup(self, kind, onset, rng):
        self.kind, self.onset, self.truth = kind, onset, []
        if kind in ("style_big", "temporary", "drift"):
            a, b = rng.choice(BIG)
        elif kind == "style_small":
            a, b = rng.choice(SMALL)
        else:
            a = b = rng.choice(("tight", "aggressive", "positional"))
        self.styles = (a, b)
        self.extra = rng.choice(GATED) if kind == "trait_on" else None
        self._set_style(a)
        self.traits["base_style"] = a
        return a

    def _set_style(self, s, mix=None):
        g = dict(STARTING_STYLES[s]) if mix is None else mix
        self.genome = g
        self.p = {**self.DEFAULTS, **to_params(g)}

    def end_hand(self, res):
        super().end_hand(res)
        k, a, b = self.hand_no, *self.styles
        if self.kind in ("style_big", "style_small") and k == self.onset:
            self._set_style(b)
            self.truth.append((k, f"{a}->{b}"))
        elif self.kind == "trait_on" and k == self.onset:
            self.strength[self.extra] = 0.6
            self.truth.append((k, f"+{self.extra}"))
        elif self.kind == "temporary":
            if k == self.onset:
                self._set_style(b)
                self.truth.append((k, f"{a}->{b} (30 hands)"))
            elif k == self.onset + 30:
                self._set_style(a)
                self.truth.append((k, f"back to {a}"))
        elif self.kind == "drift" and self.onset <= k <= self.onset + 120:
            w = (k - self.onset) / 120
            ga, gb = STARTING_STYLES[a], STARTING_STYLES[b]
            self._set_style(None, {x: (1 - w) * ga[x] + w * gb[x] for x in ga})
            if k == self.onset:
                self.truth.append((k, f"drift {a}->{b} start"))


class Tap(Agent):
    """Per hand the player played: public observations, public context, and (scoring only) own pre-flop pct."""

    def __init__(self, inner, session):
        super().__init__(0)
        self.inner, self.rows, self.cur, self.session = inner, [], None, session

    def new_hand(self, seat, n):
        super().new_hand(seat, n)
        self.inner.new_hand(seat, n)
        self.cur = None

    def act(self, obs):
        if self.cur is None:
            tc = obs.tournament or {}
            self.cur = {"bb_stack": round((obs.my_stack + obs.my_bet) / max(1, obs.bb), 1),
                        "left": obs.n_players,
                        "level": tc.get("level", 0), "pct": round(pct(obs.hole), 3), "s": self.session}
        return self.inner.act(obs)

    def end_hand(self, res):
        self.inner.end_hand(res)
        seat = self.seat
        ev = [e for e in res.history if e.seat == seat]
        pre = [e for e in ev if e.street == 0]
        post = [e for e in ev if e.street > 0]
        o = {"vp": None, "pfr": None, "ftb": [], "agg": []}
        if pre:
            o["vp"] = int(any(e.kind == "r" or (e.kind == "c" and e.to_call > 0) for e in pre))
            o["pfr"] = int(any(e.kind == "r" for e in pre))
        for e in post:
            if e.to_call > 0:
                o["ftb"].append(int(e.kind == "f"))
            if e.kind in ("r", "c") and not (e.kind == "c" and e.to_call == 0):
                o["agg"].append(int(e.kind == "r"))
        shown = res.shown[seat] if seat < len(res.shown) else None
        o["sd"] = None if not shown else int(pct(shown) > 0.4)
        ctx = self.cur or {"bb_stack": None, "left": res.n_players, "level": None, "pct": None, "s": self.session}
        self.rows.append({**ctx, **o, "won_bb": round(res.payoffs[seat] / max(1, res.bb), 1)})
        self.cur = None


def one(job):
    seed, g = job
    cfg = PRESETS["standard"]
    rng = random.Random(f"change-audit/{seed}/{g}")
    agents, meta = [], []
    for k in range(2):
        kind, onset = rng.choice(KINDS), rng.choice(ONSETS)
        a = Changer(derive("change-audit/1", seed, g, 0, 2 * k) % (2**31), ("tight", {}))
        base = a.setup(kind, onset, rng)
        tw = TV.Mix(derive("change-audit/1", seed, g, 0, 2 * k + 1) % (2**31), (base, {}))
        agents += [a, tw]
        meta += [{"role": "changer", "kind": kind, "onset": onset, "styles": a.styles, "extra": a.extra},
                 {"role": "twin", "kind": kind, "onset": onset, "styles": [base, base]}]
    tp = TV.Mix(derive("change-audit/1", seed, g, 0, 4) % (2**31), ("tight", {"tilt": 0.6, "fear": 0.5}))
    agents.append(tp)
    meta.append({"role": "tilt_prone", "kind": "state", "styles": ["tight", "tight"]})
    comp = rng.choice(TV.COMPETENT)
    agents.append(make(comp, derive("change-audit/1", seed, g, 0, 5) % (2**31)))
    meta.append({"role": "competent", "kind": comp})
    taps = [Tap(a, 0) for a in agents]
    for s in range(SESSIONS):
        for t in taps:
            t.session = s
        play_tournament(taps, seating_for(s % 6, 6), cfg, seed, g, s)
    out = []
    for m, a, t in zip(meta, agents, taps):
        truth = list(getattr(a, "truth", []))
        states = [x for x in getattr(a, "state_log", [])]
        out.append({**m, "group": g, "truth": truth, "state_log": states, "rows": t.rows})
    return out


def collect(a):
    check_seed(a.seed)
    rows = []
    with Pool(a.workers) as p:
        for r in p.imap_unordered(one, [(a.seed, g) for g in range(a.groups)]):
            rows += r
    json.dump({"seed": a.seed, "groups": a.groups, "players": rows}, open(a.out, "w"))
    print(len(rows), "players")


# ------------------------------------------------------------------ analysis
def sband(x):
    return "na" if x is None else "<10" if x < 10 else "10-20" if x < 20 else "20-40" if x < 40 else "40+"


def ctx_key(r, stat):
    stage = "hu" if r["left"] <= 2 else "late" if r["left"] <= 4 else "early"
    return f"{stat}|{stage}|{sband(r['bb_stack'])}"


def obs_stream(p, stat):
    """(hand index, x) pairs in order for one stat."""
    out = []
    for i, r in enumerate(p["rows"]):
        v = r.get(stat)
        if v is None:
            continue
        if isinstance(v, list):
            out += [(i, x) for x in v]
        else:
            out.append((i, v))
    return out


def fit_expect(players):
    c = defaultdict(lambda: [0, 0])
    for p in players:
        if p["role"] not in ("twin", "competent"):
            continue
        for stat in STATS + ("sd",):
            for i, x in obs_stream(p, stat):
                for k in (ctx_key(p["rows"][i], stat), f"{stat}|all"):
                    c[k][0] += x
                    c[k][1] += 1
        for r in p["rows"]:
            if r["vp"] is not None and r["pct"] is not None:
                k = f"vpfull|{min(9, int(r['pct'] * 10))}|{ctx_key(r, 'vp').split('|', 1)[1]}"
                c[k][0] += r["vp"]
                c[k][1] += 1
                k2 = f"vpfull|{min(9, int(r['pct'] * 10))}|all"
                c[k2][0] += r["vp"]
                c[k2][1] += 1
    return {k: (h + 1) / (n + 2) for k, (h, n) in c.items() if n >= 30}


class Resid:
    """ChangeDetector's window test on residuals x - e (e = expected rate in context)."""

    def __init__(self, window=15, z=3.0, min_n=10, discount=0.2):
        self.window, self.z, self.min_n, self.discount = window, z, min_n, discount
        self.recent = deque(maxlen=window)
        self.old = [0.0, 0.0, 0.0]  # sum resid, sum var, n

    def add(self, x, e):
        if len(self.recent) == self.window:
            r0, v0 = self.recent[0]
            self.old[0] += r0
            self.old[1] += v0
            self.old[2] += 1
        self.recent.append((x - e, e * (1 - e)))
        n1, n2 = len(self.recent), self.old[2]
        if n1 < self.min_n or n2 < self.min_n:
            return False
        m1 = sum(r for r, _ in self.recent) / n1
        v1 = sum(v for _, v in self.recent) / n1 ** 2
        m2 = self.old[0] / n2
        v2 = self.old[1] / n2 ** 2
        if abs(m1 - m2) / math.sqrt(max(1e-9, v1 + v2)) > self.z:
            self.old = [x * self.discount for x in self.old]
            return True
        return False


def alarms(p, det, z, expect):
    """Hand indices of alarms for one player under detector det at threshold z (merged across stats)."""
    hits = set()
    stats = {"D1": STATS, "D2": STATS, "D2s": STATS + ("sd",), "D3": ("vpfull",) + STATS[1:]}[det]
    for stat in stats:
        d = ChangeDetector(z=z) if det == "D1" else Resid(z=z)
        if stat == "vpfull":
            seq = []
            for i, r in enumerate(p["rows"]):
                if r["vp"] is not None and r["pct"] is not None:
                    dec = min(9, int(r["pct"] * 10))
                    rest = ctx_key(r, "vp").split("|", 1)[1]
                    e = expect.get(f"vpfull|{dec}|{rest}", expect.get(f"vpfull|{dec}|all", 0.5))
                    seq.append((i, r["vp"], e))
        else:
            seq = [(i, x, expect.get(ctx_key(p["rows"][i], stat), expect.get(f"{stat}|all", 0.5)))
                   for i, x in obs_stream(p, stat)]
        for i, x, e in seq:
            fired = d.add(bool(x)) if det == "D1" else d.add(x, e)
            if fired:
                hits.add(i)
    out = []
    for i in sorted(hits):
        if not out or i - out[-1] >= 10:
            out.append(i)
    return out


def oracle(p, k, horizon, expect, full=False):
    """Known change point k: is the after-vs-before difference significant (|z| >= 2 on any stat)?"""
    zs = []
    for stat in (("vpfull",) if full else STATS):
        if stat == "vpfull":
            seq = [(i, r["vp"], expect.get(f"vpfull|{min(9, int(r['pct'] * 10))}|all", 0.5))
                   for i, r in enumerate(p["rows"]) if r["vp"] is not None and r["pct"] is not None]
        else:
            seq = [(i, x, expect.get(ctx_key(p["rows"][i], stat), 0.5)) for i, x in obs_stream(p, stat)]
        b = [(x - e, e * (1 - e)) for i, x, e in seq if i < k]
        a = [(x - e, e * (1 - e)) for i, x, e in seq if k <= i < k + horizon]
        if len(a) < 5 or len(b) < 5:
            continue
        m = sum(r for r, _ in a) / len(a) - sum(r for r, _ in b) / len(b)
        v = sum(v for _, v in a) / len(a) ** 2 + sum(v for _, v in b) / len(b) ** 2
        zs.append(abs(m) / math.sqrt(max(1e-9, v)))
    return bool(zs) and max(zs) >= 2


def analyse(a):
    fitp = json.load(open(a.fit))["players"]
    expect = fit_expect(fitp)
    d = json.load(open(a.input))
    players = d["players"]
    res = {"fit": a.fit, "input": a.input, "detectors": {}}
    # changes to judge: (player, change hand, judge window end, label)
    for det in ("D1", "D2", "D2s", "D3"):
        for z in a.z:
            key = f"{det}@{z}"
            by_kind = defaultdict(lambda: {"judged": 0, "detected": 0, "delays": []})
            by_onset = defaultdict(lambda: [0, 0])
            fa_hands, fa_n = 0, 0
            fa_ctx = defaultdict(lambda: [0, 0])
            per_session = []
            state_in, state_out = [0, 0], [0, 0]
            twin_of = {}
            for i, p in enumerate(players):
                if p["role"] == "changer" and i + 1 < len(players) and players[i + 1]["role"] == "twin":
                    twin_of[i] = players[i + 1]
            for pi, p in enumerate(players):
                al = alarms(p, det, z, expect)
                n = len(p["rows"])
                if p["role"] == "changer" and p["truth"]:
                    k = p["truth"][0][0]
                    end = min(k + a.window, n)
                    if end - k < 30:
                        continue
                    hit = [i for i in al if k <= i < end]
                    st = by_kind[p["kind"]]
                    st["judged"] += 1
                    by_onset[p["onset"]][1] += 1
                    tw = twin_of.get(pi)
                    if tw is not None:  # chance: the stationary twin alarming in the same hand window
                        tal = alarms(tw, det, z, expect)
                        st["twin_hit"] = st.get("twin_hit", 0) + bool([i for i in tal if k <= i < min(k + a.window, len(tw["rows"]))])
                    if hit:
                        st["detected"] += 1
                        st["delays"].append(hit[0] - k)
                        by_onset[p["onset"]][0] += 1
                elif p["role"] == "twin":
                    fa_hands += n
                    fa_n += len(al)
                    for i, r in enumerate(p["rows"]):
                        ck = ctx_key(r, "x").split("|", 1)[1]
                        fa_ctx[ck][1] += 1
                        fa_ctx[ck][0] += i in al
                    for s in range(SESSIONS):
                        idx = [i for i, r in enumerate(p["rows"]) if r["s"] == s]
                        if idx:
                            per_session.append(sum(1 for i in al if i in idx))
                elif p["role"] == "tilt_prone":
                    rows = p["rows"]
                    inwin = set()
                    for i, r in enumerate(rows):
                        if r["won_bb"] <= -25:
                            inwin |= set(range(i + 1, i + 31))
                    for i in range(n):
                        (state_in if i in inwin else state_out)[1] += 1
                    for i in al:
                        (state_in if i in inwin else state_out)[0] += 1
            out = {"by_kind": {}, "by_onset": {o: round(h / max(1, n), 3) for o, (h, n) in sorted(by_onset.items())}}
            for kd, st in by_kind.items():
                dl = sorted(st["delays"])
                out["by_kind"][kd] = {"judged": st["judged"], "detected": round(st["detected"] / max(1, st["judged"]), 3),
                                      "median_delay": dl[len(dl) // 2] if dl else None,
                                      "twin_same_window": round(st.get("twin_hit", 0) / max(1, st["judged"]), 3)}
            tot_j = sum(s["judged"] for s in by_kind.values())
            out["detected_all"] = round(sum(s["detected"] for s in by_kind.values()) / max(1, tot_j), 3)
            out["twin_same_window_all"] = round(sum(s.get("twin_hit", 0) for s in by_kind.values()) / max(1, tot_j), 3)
            out["false_alarms_per_100_hands_twins"] = round(100 * fa_n / max(1, fa_hands), 3)
            out["twin_sessions_with_alarm"] = round(sum(x > 0 for x in per_session) / max(1, len(per_session)), 3)
            out["fa_by_context_per_100"] = {c: round(100 * h / n, 2) for c, (h, n) in sorted(fa_ctx.items()) if n >= 200}
            out["tilt_prone_alarms_per_100"] = {"in_state_window": round(100 * state_in[0] / max(1, state_in[1]), 2),
                                                "outside": round(100 * state_out[0] / max(1, state_out[1]), 2)}
            res["detectors"][key] = out
            print(key, "detect", out["detected_all"], "twin-chance", out["twin_same_window_all"], "FA/100", out["false_alarms_per_100_hands_twins"],
                  "kinds", {k: v["detected"] for k, v in out["by_kind"].items()}, flush=True)
    # oracle ceiling: the change point is KNOWN; is after-vs-before significant? Same test on the matched
    # stationary twin at the same hand = the chance rate of that test.
    orc = {}
    for full in (False, True):
        for hz in (30, 60, 120, 250):
            c = defaultdict(lambda: [0, 0, 0])
            for i, p in enumerate(players):
                if p["role"] != "changer" or not p["truth"]:
                    continue
                k = p["truth"][0][0]
                tw = players[i + 1] if i + 1 < len(players) and players[i + 1]["role"] == "twin" else None
                if len(p["rows"]) - k < hz or tw is None or len(tw["rows"]) - k < hz:
                    continue
                kd = "temporary" if p["kind"] == "temporary" and hz <= 30 else p["kind"]
                if p["kind"] == "temporary" and hz > 30:
                    continue  # the episode lasts 30 hands
                c[kd][1] += 1
                c[kd][0] += oracle(p, k, hz, expect, full)
                c[kd][2] += oracle(tw, k, hz, expect, full)
            orc[f"{'full' if full else 'public'}_{hz}"] = {kd: {"n": n, "changer": round(h / n, 3),
                                                                 "twin_chance": round(t / n, 3)}
                                                           for kd, (h, n, t) in c.items()}
    res["oracle_known_change_point"] = orc
    # existing PlayerModel reproduction at its default (z = 3) on twins, for reference
    print("oracle", json.dumps(orc))
    # evidence: hands per player per SNG
    hs = [sum(1 for r in p["rows"] if r["s"] == s) for p in players for s in range(SESSIONS)]
    res["hands_per_player_sng"] = round(sum(hs) / len(hs), 1)
    json.dump(res, open(a.out, "w"), indent=1)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("collect")
    c.add_argument("--seed", type=int, required=True)
    c.add_argument("--groups", type=int, default=200)
    c.add_argument("--workers", type=int, default=4)
    c.add_argument("--out", required=True)
    n = sp.add_parser("analyse")
    n.add_argument("--fit", required=True)
    n.add_argument("--input", required=True)
    n.add_argument("--z", type=float, nargs="+", default=[2.0, 3.0, 4.0])
    n.add_argument("--window", type=int, default=60, help="hands after a change in which a detection counts")
    n.add_argument("--out", required=True)
    a = ap.parse_args()
    {"collect": collect, "analyse": analyse}[a.cmd](a)


if __name__ == "__main__":
    main()
