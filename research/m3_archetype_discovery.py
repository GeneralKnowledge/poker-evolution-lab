"""Discovery test for Behavioural Archetypes (M3/M5; user, 21 Dec 22:16), basic version.

Question: from public play alone (actions, sizes, and cards shown at showdown), does an observer discover each
archetype's hidden traits, without inventing traits the player does not have?

Table: observer (the reference, recording every public hand result), one archetype, its FIXED TWIN (same base
style, every trait off: `,off`), and three competent players (tight, positional, aggressive). Deep 200 bb
structure by default (more hands per opponent).

Public trait signals (each a rate per player, computed only from what an observer sees):
  ace_attachment   share of hands shown at showdown after calling a pre-flop raise that are a non-premium ace
  fit_or_fold      fold rate facing a flop bet
  concealment      share of hands shown with two pair or better where the player checked with no bet to face
  sunk_cost        share of shown hands that called a turn or river bet with high card only
  chase            share of shown hands that called a flop or turn bet holding a flush / open-ended draw then
  good_fold        fold rate facing a turn or river bet of at least 0.9 pot
  tilt             raise share of actions in the 30 hands after losing >= 25 bb, minus the player's own rest
  fear             voluntary-play rate in the 25 hands after losing >= 25 bb, minus the rest (negative = fear)
  overconfidence   voluntary-play rate in the 20 hands after winning >= 20 bb, minus the rest
A signal is FLAGGED for a player when it differs from the untraited population's rate (all twins and
competent players in the same run) by z >= 2 in the trait's direction (binomial standard error at the player's
count; state signals use a two-proportion test against the player's own rest). Truth = trait strength >= 0.3.

Reported per profile: per trait, flag rate within ONE session (single SNG, what an observer can learn in time)
and over all sessions pooled; false flags on the twin (same style, no traits: "style is not a trait"); and for
shifted profiles, signals before and after the change.

    PYTHONPATH=. python research/m3_archetype_discovery.py --seed 68 --blocks 10 --out results/m3_archetypes_68.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from multiprocessing import Pool

sys.path.insert(0, ".")
from poker.agents.archetypes import PROFILES, has_draw  # noqa: E402
from poker.agents.base import Agent  # noqa: E402
from poker.reads.regime import made_class  # noqa: E402
from poker.strategy.cards import hand_class  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive, play_tournament  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402

COMPETENT = ["style:tight", "style:positional", "style:aggressive"]
SIGNALS = ("ace_attachment", "fit_or_fold", "concealment", "sunk_cost", "chase", "good_fold", "tilt", "fear",
           "overconfidence")
DIRECTION = {s: +1 for s in SIGNALS} | {"fear": -1}
PREMIUM = {"AA", "KK", "QQ", "AKs", "AKo"}


class Recorder(Agent):
    def __init__(self, inner):
        super().__init__(0)
        self.inner, self.results = inner, []

    def act(self, obs):
        return self.inner.act(obs)

    def end_hand(self, res):
        self.inner.end_hand(res)
        self.results.append(res)


def _board_at(board, street):
    return board[: (0 if street == 0 else 2 + street)]


def counts(results, names):
    """name -> signal -> [hits, n]; state signals -> {'in': [h, n], 'rest': [h, n]}."""
    c = {n: {s: [0, 0] for s in SIGNALS[:6]} for n in names}
    for n in names:
        for s in ("tilt", "fear", "overconfidence"):
            c[n][s] = {"in": [0, 0], "rest": [0, 0]}
    timers = {n: {"tilt": 0, "fear": 0, "overconfidence": 0} for n in names}
    for res in results:
        for seat, name in enumerate(res.players):
            if name not in c:
                continue
            ev = [e for e in res.history if e.seat == seat]
            shown = res.shown[seat] if seat < len(res.shown) else None
            pre = [e for e in ev if e.street == 0]
            called_raise = any(e.kind == "c" and e.to_call > 0 and any(x.kind == "r" and x.street == 0 and
                               res.history.index(x) < res.history.index(e) for x in res.history) for e in pre)
            vpip = any(e.kind in ("c", "r") and (e.kind == "r" or e.to_call > 0) for e in pre)
            raises, acts = sum(e.kind == "r" for e in ev), len(ev)
            for e in ev:
                if e.street == 1 and e.to_call > 0:
                    c[name]["fit_or_fold"][1] += 1
                    c[name]["fit_or_fold"][0] += e.kind == "f"
                if e.street >= 2 and e.to_call > 0 and e.to_call >= 0.9 * max(1, e.pot_before):
                    c[name]["good_fold"][1] += 1
                    c[name]["good_fold"][0] += e.kind == "f"
            if shown:
                if called_raise:
                    c[name]["ace_attachment"][1] += 1
                    c[name]["ace_attachment"][0] += ("A" in (shown[0][0], shown[1][0])
                                                     and hand_class(list(shown)) not in PREMIUM)
                if len(res.board) >= 3 and made_class(shown, res.board) == "strong":
                    c[name]["concealment"][1] += 1
                    c[name]["concealment"][0] += any(e.street > 0 and e.kind == "c" and e.to_call == 0 for e in ev)
                if len(res.board) == 5:
                    c[name]["sunk_cost"][1] += 1
                    c[name]["sunk_cost"][0] += (made_class(shown, res.board) == "weak" and
                                                any(e.street >= 2 and e.kind == "c" and e.to_call > 0 for e in ev))
                    c[name]["chase"][1] += 1
                    c[name]["chase"][0] += any(e.street in (1, 2) and e.kind == "c" and e.to_call > 0 and
                                               has_draw(shown, _board_at(res.board, e.street)) for e in ev)
            t = timers[name]
            for s, key, val, den in (("tilt", "tilt", raises, acts), ("fear", "fear", int(vpip), 1),
                                     ("overconfidence", "overconfidence", int(vpip), 1)):
                part = "in" if t[key] > 0 else "rest"
                c[name][s][part][0] += val
                c[name][s][part][1] += den
            won = res.payoffs[seat] / max(1, res.bb)
            for k in t:
                t[k] = max(0, t[k] - 1)
            if won <= -25:
                t["tilt"], t["fear"] = 30, 25
            if won >= 20:
                t["overconfidence"] = 20
    return c


def z_rate(h, n, p0):
    if n < 5:
        return None
    se = math.sqrt(max(1e-9, p0 * (1 - p0) / n))
    return (h / n - p0) / se


def z_two(a, b):
    (h1, n1), (h2, n2) = a, b
    if n1 < 5 or n2 < 5:
        return None
    p = (h1 + h2) / (n1 + n2)
    se = math.sqrt(max(1e-9, p * (1 - p) * (1 / n1 + 1 / n2)))
    return (h1 / n1 - h2 / n2) / se


def flags(cn, base):
    out = {}
    for s in SIGNALS:
        if s in ("tilt", "fear", "overconfidence"):
            z = z_two(cn[s]["in"], cn[s]["rest"])
        else:
            z = z_rate(cn[s][0], cn[s][1], base[s])
        out[s] = None if z is None else (z * DIRECTION[s] >= 2)
    return out


def one(job):
    spec, seed, t, preset = job
    cfg = PRESETS[preset]
    rows = []
    for r in range(cfg.entrants):
        lineup = ["e1b_hu", spec, spec.split(",")[0] + ",off"] + COMPETENT
        agents = [make(s, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, s in enumerate(lineup)]
        agents[0] = Recorder(agents[0])
        h = play_tournament(agents, seating_for(r, cfg.entrants), cfg, seed, t, r)
        names = h["names"]
        cnt = counts(agents[0].results, names[1:])
        shift = agents[1].switch_log[0][0] if agents[1].switch_log else None
        split = None
        if shift is not None:
            mine = [res for res in agents[0].results if names[1] in res.players]
            split = {"before": counts(mine[:shift], [names[1]])[names[1]],
                     "after": counts(mine[shift:], [names[1]])[names[1]]}
        rows.append({"arch": cnt[names[1]], "twin": cnt[names[2]], "pop": [cnt[n] for n in names[2:]],
                     "truth": agents[1].traits, "shift": shift, "split": split,
                     "fired": len(agents[1].fired), "hands": agents[1].hand_no})
    return spec, rows


def pooled_base(rows):
    tot = {s: [0, 0] for s in SIGNALS[:6]}
    for row in rows:
        for pc in row["pop"]:
            for s in tot:
                tot[s][0] += pc[s][0]
                tot[s][1] += pc[s][1]
    return {s: (h + 1) / (n + 2) for s, (h, n) in tot.items()}


def add(a, b):
    if isinstance(a, dict):
        return {k: add(a[k], b[k]) for k in a}
    return [a[0] + b[0], a[1] + b[1]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--blocks", type=int, default=10)
    ap.add_argument("--preset", default="deep200")
    ap.add_argument("--profiles", nargs="+",
                    default=list(PROFILES) + ["ace_believer,shift=tilter@60", "trapper,shift=frightened_tight@60"])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    check_seed(a.seed)
    by = defaultdict(list)
    with Pool(a.workers) as p:
        for spec, rows in p.imap_unordered(one, [(f"arch:{pr}", a.seed, t, a.preset) for pr in a.profiles
                                                 for t in range(a.blocks)]):
            by[spec] += rows
    allrows = [r for rows in by.values() for r in rows]
    base = pooled_base(allrows)
    res = {"seed": a.seed, "preset": a.preset, "blocks": a.blocks, "population_base": base, "profiles": {}}
    tp = fp = fn = 0
    for spec, rows in by.items():
        name = spec.split(":")[1]
        first = name.split(",")[0]
        truth = {t for t, v in PROFILES[first][1].items() if v >= 0.3 and t in SIGNALS}
        after = None
        if "shift=" in name:
            after = name.split("shift=")[1].split("@")[0]
        sess = defaultdict(lambda: [0, 0])
        twin = defaultdict(lambda: [0, 0])
        for row in rows:
            for s, f in flags(row["arch"], base).items():
                if f is not None:
                    sess[s][0] += f
                    sess[s][1] += 1
            for s, f in flags(row["twin"], base).items():
                if f is not None:
                    twin[s][0] += f
                    twin[s][1] += 1
        pooled_counts = rows[0]["arch"]
        for row in rows[1:]:
            pooled_counts = add(pooled_counts, row["arch"])
        pf = flags(pooled_counts, base)
        prof = {"truth_traits": sorted(truth), "hands_per_session": round(sum(r["hands"] for r in rows) / len(rows), 1),
                "deviations_per_session": round(sum(r["fired"] for r in rows) / len(rows), 1),
                "session_flag_rate": {s: round(h / n, 3) for s, (h, n) in sess.items() if n},
                "pooled_flag": pf, "twin_false_flag_rate": {s: round(h / n, 3) for s, (h, n) in twin.items() if n}}
        for s in SIGNALS:
            if pf[s] is None or after:  # shifted profiles are judged before / after, not pooled
                continue
            tp += pf[s] and s in truth
            fp += pf[s] and s not in truth
            fn += (not pf[s]) and s in truth
        shifted = [r for r in rows if r["split"]]
        if shifted:
            b = shifted[0]["split"]["before"]
            af = shifted[0]["split"]["after"]
            for r in shifted[1:]:
                b, af = add(b, r["split"]["before"]), add(af, r["split"]["after"])
            prof["shift"] = {"truth_before": sorted(truth),
                             "truth_after": sorted(t for t, v in PROFILES[after][1].items() if v >= 0.3),
                             "before": flags(b, base), "after": flags(af, base),
                             "sessions_reaching_shift": len(shifted)}
        res["profiles"][spec] = prof
        print(spec, "truth", sorted(truth), "pooled flags", sorted(s for s, f in pf.items() if f),
              "| session rates", {s: v for s, v in prof["session_flag_rate"].items() if v > 0.15}, flush=True)
    res["pooled_discovery"] = {"true_flags": tp, "false_flags": fp, "missed": fn}
    print(res["pooled_discovery"])
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
