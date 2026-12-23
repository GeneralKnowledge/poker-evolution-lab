"""Change detection v2: collect controlled changers, calibrate thresholds, evaluate excess over matched twins.
Pre-registration: experiments/change_v2_prereg.md. Audit: experiments/change_audit.md.

Training / dev pattern: tight <-> aggressive, persistent shift or 30-hand episode, onset 30 / 80 / 150 / 250,
no traits. Held-out pattern (only with --heldout): tight <-> mathematical (a large pair never used before),
onsets 50 / 120 / 200, 40-hand episodes, and every changer AND its twin carry the same random trait mix (state
traits included), so tilt / fear episodes are present in both and must not pass as player changes.

    PYTHONPATH=. python research/change_v2.py collect --seed 94 --groups 250 --out /tmp/cv2_94.json
    PYTHONPATH=. python research/change_v2.py evaluate --context /tmp/ca_92.json --calib /tmp/cv2_94.json --input /tmp/cv2_95.json --out ...
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import defaultdict
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.agents.genome import STARTING_STYLES, to_params  # noqa: E402
from poker.reads.change import ChangeDetector  # noqa: E402
from poker.reads.change_v2 import STATS, ChangeV2  # noqa: E402
from research import change_audit as CA  # noqa: E402
from research import trait_v2 as TV  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive, play_tournament  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402

SESSIONS = 5
WINDOW = 60  # a detection counts within this many hands after the change
TRAIN = {"pair": ("tight", "aggressive"), "onsets": (30, 80, 150, 250), "episode": 30, "traits": False}
HELDOUT = {"pair": ("tight", "mathematical"), "onsets": (50, 120, 200), "episode": 40, "traits": True}
FA_TARGET = 0.20  # alarms per 100 hands on stationary twins, both detectors calibrated to it on dev


class Changer(TV.Mix):
    def setup(self, kind, onset, a, b, episode):
        self.kind, self.onset, self.styles, self.episode, self.truth = kind, onset, (a, b), episode, []
        self._style(a)

    def _style(self, s):
        self.genome = dict(STARTING_STYLES[s])
        self.p = {**self.DEFAULTS, **to_params(self.genome)}

    def end_hand(self, res):
        super().end_hand(res)
        k, (a, b) = self.hand_no, self.styles
        if k == self.onset:
            self._style(b)
            self.truth.append((k, f"{a}->{b}"))
        elif self.kind == "episode" and k == self.onset + self.episode:
            self._style(a)
            self.truth.append((k, f"back to {a}"))


def one(job):
    seed, g, heldout = job
    pat = HELDOUT if heldout else TRAIN
    cfg = PRESETS["standard"]
    rng = random.Random(f"change-v2/{seed}/{g}/{int(heldout)}")
    agents, meta = [], []
    for k in range(2):
        kind = rng.choice(("shift", "episode"))
        onset = rng.choice(pat["onsets"])
        a, b = pat["pair"] if rng.random() < 0.5 else pat["pair"][::-1]
        traits = TV.draw_mix(rng, False)[1] if pat["traits"] else {}
        ch = Changer(derive("change-v2/1", seed, g, 0, 2 * k) % (2**31), (a, traits))
        ch.setup(kind, onset, a, b, pat["episode"])
        tw = TV.Mix(derive("change-v2/1", seed, g, 0, 2 * k + 1) % (2**31), (a, dict(traits)))
        agents += [ch, tw]
        meta += [{"role": "changer", "kind": kind, "onset": onset, "styles": [a, b], "traits": traits},
                 {"role": "twin", "kind": kind, "onset": onset, "styles": [a, a], "traits": traits}]
    tp = TV.Mix(derive("change-v2/1", seed, g, 0, 4) % (2**31), ("tight", {"tilt": 0.6, "fear": 0.5}))
    agents.append(tp)
    meta.append({"role": "tilt_prone"})
    comp = rng.choice(TV.COMPETENT)
    agents.append(make(comp, derive("change-v2/1", seed, g, 0, 5) % (2**31)))
    meta.append({"role": "competent", "kind": comp})
    taps = [CA.Tap(x, 0) for x in agents]
    for s in range(SESSIONS):
        for t in taps:
            t.session = s
        play_tournament(taps, seating_for(s % 6, 6), cfg, seed, g, s)
    return [{**m, "group": g, "truth": list(getattr(x, "truth", [])), "rows": t.rows}
            for m, x, t in zip(meta, agents, taps)]


def collect(a):
    check_seed(a.seed, allow_confirm=a.heldout)
    if a.seed >= 500 and not a.heldout:
        raise SystemExit("confirmation seeds need --heldout")
    rows = []
    with Pool(a.workers) as p:
        for r in p.imap_unordered(one, [(a.seed, g, a.heldout) for g in range(a.groups)]):
            rows += r
    json.dump({"seed": a.seed, "heldout": a.heldout, "groups": a.groups, "players": rows}, open(a.out, "w"))
    print(len(rows), "players")


# ------------------------------------------------------------------ detectors
def hand_obs(p, expect):
    """Per hand: {stat: [(x, e), ...]} with e the context-expected rate (stationary training players)."""
    out = []
    for r in p["rows"]:
        o = {}
        for s in STATS:
            v = r.get(s)
            vals = [] if v is None else (v if isinstance(v, list) else [v])
            e = expect.get(CA.ctx_key(r, s), expect.get(f"{s}|all", 0.5))
            o[s] = [(x, e) for x in vals]
        out.append(o)
    return out


def alarms_v2(p, expect, th):
    det = ChangeV2(threshold=th)
    out = []
    for i, o in enumerate(hand_obs(p, expect)):
        if det.add_hand(o):
            out.append(i)
    return out


def alarms_d1(p, z):
    hits = set()
    for s in STATS:
        d = ChangeDetector(z=z)
        for i, x in CA.obs_stream(p, s):
            if d.add(bool(x)):
                hits.add(i)
    out = []
    for i in sorted(hits):
        if not out or i - out[-1] >= 10:
            out.append(i)
    return out


def pairs(players):
    return [(p, players[i + 1]) for i, p in enumerate(players)
            if p["role"] == "changer" and i + 1 < len(players) and players[i + 1]["role"] == "twin"]


def judge(players, fn):
    """Per changer-twin pair: (changer detected within WINDOW after onset, twin alarmed in the same hands)."""
    res = []
    for ch, tw in pairs(players):
        if not ch["truth"]:
            continue
        k = ch["truth"][0][0]
        if len(ch["rows"]) - k < 30 or len(tw["rows"]) - k < 30:
            continue
        ca, ta = fn(ch), fn(tw)
        hit = [i for i in ca if k <= i < k + WINDOW]
        res.append({"kind": ch["kind"], "onset": ch["onset"], "det": int(bool(hit)),
                    "twin": int(any(k <= i < k + WINDOW for i in ta)), "delay": hit[0] - k if hit else None})
    return res


def fa_stats(players, fn):
    n = a_ = 0
    ctx = defaultdict(lambda: [0, 0])
    for p in players:
        if p["role"] != "twin":
            continue
        al = set(fn(p))
        n += len(p["rows"])
        a_ += len(al)
        for i, r in enumerate(p["rows"]):
            st = "early" if r["left"] > 4 else "late_hu"
            ctx[st][1] += 1
            ctx[st][0] += i in al
    early = ctx["early"][0] / max(1, ctx["early"][1])
    late = ctx["late_hu"][0] / max(1, ctx["late_hu"][1])
    return {"per_100": round(100 * a_ / max(1, n), 3), "early_per_100": round(100 * early, 3),
            "late_hu_per_100": round(100 * late, 3), "late_over_early": round(late / early, 2) if early else None}


def tilt_stats(players, fn):
    inn, out = [0, 0], [0, 0]
    for p in players:
        if p["role"] != "tilt_prone":
            continue
        rows, win = p["rows"], set()
        for i, r in enumerate(rows):
            if r["won_bb"] <= -25:
                win |= set(range(i + 1, i + 31))
        al = set(fn(p))
        for i in range(len(rows)):
            b = inn if i in win else out
            b[1] += 1
            b[0] += i in al
    return {"in_state_window_per_100": round(100 * inn[0] / max(1, inn[1]), 3),
            "outside_per_100": round(100 * out[0] / max(1, out[1]), 3)}


def calibrate(players, expect):
    """Thresholds giving FA_TARGET alarms per 100 stationary-twin hands (closest from below if possible)."""
    out = {}
    for name, grid, fn in (("v2", [12, 13, 14, 15, 16, 17, 18, 20], lambda th: (lambda p: alarms_v2(p, expect, th))),
                           ("d1", [2.9, 2.95, 3.0, 3.05, 3.1, 3.15, 3.2, 3.3], lambda z: (lambda p: alarms_d1(p, z)))):
        curve = [(th, fa_stats(players, fn(th))["per_100"]) for th in grid]
        ok = [c for c in curve if c[1] <= FA_TARGET]
        pick = min(ok, key=lambda c: c[0]) if ok else max(curve, key=lambda c: c[0])
        out[name] = {"threshold": pick[0], "fa_per_100": pick[1], "curve": curve}
        print("calib", name, curve, "->", pick, flush=True)
    return out


def boot(rows_a, rows_b, reps=1000, seed=0):
    """Paired bootstrap over changer-twin pairs: excess(a) - excess(b) and excess(a), excess = det - twin."""
    rng = random.Random(seed)
    n = len(rows_a)
    da, dd = [], []
    for _ in range(reps):
        idx = [rng.randrange(n) for _ in range(n)]
        ea = sum(rows_a[i]["det"] - rows_a[i]["twin"] for i in idx) / n
        eb = sum(rows_b[i]["det"] - rows_b[i]["twin"] for i in idx) / n
        da.append(ea)
        dd.append(ea - eb)
    da.sort()
    dd.sort()
    q = lambda v: [round(v[int(0.025 * len(v))], 3), round(v[int(0.975 * len(v)) - 1], 3)]  # noqa: E731
    return q(da), q(dd)


def summarise(rows):
    by = defaultdict(list)
    for r in rows:
        by[r["kind"]].append(r)
        by[f"onset {r['onset']}"].append(r)
    f = lambda rs: {"n": len(rs), "detected": round(sum(r["det"] for r in rs) / len(rs), 3),  # noqa: E731
                    "twin": round(sum(r["twin"] for r in rs) / len(rs), 3),
                    "excess": round(sum(r["det"] - r["twin"] for r in rs) / len(rs), 3),
                    "median_delay": (sorted(r["delay"] for r in rs if r["delay"] is not None) or [None])[
                        len([r for r in rs if r["delay"] is not None]) // 2]}
    return {"all": f(rows), **{k: f(v) for k, v in sorted(by.items())}}


def evaluate(a):
    ctx = json.load(open(a.context))
    expect = ctx["expect"] if "expect" in ctx else CA.fit_expect(ctx["players"])
    if a.thresholds:
        cal = json.load(open(a.thresholds))["calibration"]
    else:
        cp = json.load(open(a.calib))
        assert not cp["heldout"]
        cal = calibrate(cp["players"], expect)
    d = json.load(open(a.input))
    if d["heldout"] and not a.heldout:
        raise SystemExit("held-out data needs --heldout")
    P = d["players"]
    fv = lambda p: alarms_v2(p, expect, cal["v2"]["threshold"])  # noqa: E731
    fd = lambda p: alarms_d1(p, cal["d1"]["threshold"])  # noqa: E731
    rv, rd = judge(P, fv), judge(P, fd)
    ex_v, diff = boot(rv, rd, reps=a.reps)
    ex_d, _ = boot(rd, rv, reps=a.reps)
    res = {"input": a.input, "calibration": cal, "pairs_judged": len(rv),
           "v2": {"summary": summarise(rv), "false_alarms": fa_stats(P, fv), "tilt_prone": tilt_stats(P, fv),
                  "excess_ci": ex_v},
           "d1": {"summary": summarise(rd), "false_alarms": fa_stats(P, fd), "tilt_prone": tilt_stats(P, fd),
                  "excess_ci": ex_d},
           "v2_minus_d1_excess_ci": diff}
    for k in ("v2", "d1"):
        print(k, res[k]["summary"]["all"], "excessCI", res[k]["excess_ci"], res[k]["false_alarms"], res[k]["tilt_prone"])
        print("   ", {kk: (v["excess"], v["n"]) for kk, v in res[k]["summary"].items() if kk != "all"})
    print("v2-d1 excess CI", diff)
    json.dump(res, open(a.out, "w"), indent=1)


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("collect")
    c.add_argument("--seed", type=int, required=True)
    c.add_argument("--groups", type=int, default=250)
    c.add_argument("--workers", type=int, default=4)
    c.add_argument("--heldout", action="store_true")
    c.add_argument("--out", required=True)
    e = sp.add_parser("evaluate")
    e.add_argument("--context", required=True)
    e.add_argument("--calib")
    e.add_argument("--thresholds", help="reuse the calibration of an earlier evaluate output (frozen)")
    e.add_argument("--input", required=True)
    e.add_argument("--reps", type=int, default=1000)
    e.add_argument("--heldout", action="store_true")
    e.add_argument("--out", required=True)
    a = ap.parse_args()
    {"collect": collect, "evaluate": evaluate}[a.cmd](a)


if __name__ == "__main__":
    main()
