"""Adaptation vs the fixed twin (user, 22 Dec 12:41: "same opponent, same kinds of opportunities and comparable
tournament states before and after its switch, against its fixed twin").

Two runs with the same seed and blocks: population `changing` and `changing_fixed`. Every tournament (t, rotation)
exists in both with the same seating, the same agent seeds and the same deck for every hand number; the only
difference is that the changing opponents switch behaviour and their twins do not. Until the first switch the
tournaments are identical (checked: shared prefix of hands).

For each changing opponent o with a recorded switch at hand H >= 10 in tournament (t, r), the SAME split H is
applied to the twin tournament. For the agent under study (every slot with that spec) and each opportunity type
(facing o's bet or raise, pre-flop / post-flop), we take its fold rate before H and from H+3 on, in both runs:

  difference-in-differences  DiD = (after - before)_changing - (after - before)_fixed

The twin carries the same tournament clock, blinds and stack drift, so stage effects cancel. We also report the
opponent's own raise rate in both runs (did it really change?) and chips the agent won from o after H, per
tournament, changing minus fixed. 95% intervals: bootstrap over tournaments.
"""
from __future__ import annotations

from collections import defaultdict

from ..record import load_records
from .common import boot_ci, mean, r4

AFTER_GAP = 3


def _first_switch(truth):
    sw = truth.get("switch_log") or []
    hs = [s[0] for s in sw if isinstance(s, (list, tuple)) and s and isinstance(s[0], int) and s[0] >= 10]
    return hs[0] if hs else None


def _counts(rec, o, H, spec):
    """Facing-o fold counts and o's raise counts before/after H, plus chips the spec's slots won from o after H."""
    lineup = rec["lineup"]
    hands = {hd["h"]: hd for hd in rec["history"]["hands"]}
    c = defaultdict(float)
    for d in rec["decisions"]:
        h = d["h"]
        side = "before" if h < H else "after" if h >= H + AFTER_GAP else None
        if side is None:
            continue
        hd = hands[h]
        ents = hd["entrants"]
        if ents[d["seat"]] == o:
            c[f"opp_{side}_dec"] += 1
            c[f"opp_{side}_r"] += d["action"][0] == "r"
            continue
        if lineup[d["e"]] != spec or d["to_call"] <= 0:
            continue
        ag = d["last_aggressor"]
        if ag is None or ents[ag] != o:
            continue
        st = "pre" if d["street"] == 0 else "post"
        c[f"{st}_{side}_n"] += 1
        c[f"{st}_{side}_f"] += d["action"][0] == "f"
    for hd in rec["history"]["hands"]:
        if hd["h"] < H + AFTER_GAP or o not in hd["entrants"]:
            continue
        i_o = hd["entrants"].index(o)
        pay = hd["payoffs"]
        won = sum(p for p in pay if p > 0)
        if pay[i_o] < 0 and won > 0:
            for j, e in enumerate(hd["entrants"]):
                if lineup[e] == spec and pay[j] > 0:
                    c["chips_from_o_bb"] += -pay[i_o] * pay[j] / won / hd["bb"]
        elif pay[i_o] > 0:
            lost = -sum(p for p in pay if p < 0)
            for j, e in enumerate(hd["entrants"]):
                if lineup[e] == spec and pay[j] < 0 and lost > 0:
                    c["chips_from_o_bb"] -= -pay[j] * pay[i_o] / won / hd["bb"]
    return c


def collect(changing_dir: str, fixed_dir: str, spec: str) -> list:
    fixed = {(r["t"], r["rotation"]): r for r in load_records(fixed_dir)}
    rows = []
    for rc in load_records(changing_dir):
        rf = fixed.get((rc["t"], rc["rotation"]))
        if rf is None:
            continue
        for o, tr in enumerate(rc["truth"]):
            H = _first_switch(tr)
            if H is None or rc["lineup"][o] == spec:
                continue
            # identical until the switch? compare the hands strictly before H that both runs played
            hc = {hd["h"]: hd for hd in rc["history"]["hands"]}
            hf = {hd["h"]: hd for hd in rf["history"]["hands"]}
            prefix_same = all(hc[h]["actions"] == hf[h]["actions"] for h in range(min(H, len(hc), len(hf))))
            rows.append({"cluster": (rc["t"], rc["rotation"]), "opponent": rc["lineup"][o], "H": H,
                         "prefix_identical": prefix_same,
                         "chg": _counts(rc, o, H, spec), "fix": _counts(rf, o, H, spec)})
    return rows


def analyse(rows: list) -> dict:
    def rate(rs, run, key_n, key_x):
        n = sum(r[run][key_n] for r in rs)
        return sum(r[run][key_x] for r in rs) / n if n else None

    def did(rs, st):
        parts = []
        for run in ("chg", "fix"):
            b = rate(rs, run, f"{st}_before_n", f"{st}_before_f")
            a = rate(rs, run, f"{st}_after_n", f"{st}_after_f")
            if a is None or b is None:
                return None
            parts.append(a - b)
        return parts[0] - parts[1]

    def block(rs):
        cl = defaultdict(list)
        for r in rs:
            cl[r["cluster"]].append(r)
        out = {"switches": len(rs), "prefix_identical": sum(r["prefix_identical"] for r in rs)}
        for run, nm in (("chg", "changing"), ("fix", "fixed_twin")):
            out[nm] = {
                "opp_raise_before": r4(rate(rs, run, "opp_before_dec", "opp_before_r")),
                "opp_raise_after": r4(rate(rs, run, "opp_after_dec", "opp_after_r")),
                **{f"{st}_fold_{side}": r4(rate(rs, run, f"{st}_{side}_n", f"{st}_{side}_f"))
                   for st in ("pre", "post") for side in ("before", "after")},
                **{f"{st}_n_{side}": int(sum(r[run][f"{st}_{side}_n"] for r in rs))
                   for st in ("pre", "post") for side in ("before", "after")}}
        for st in ("pre", "post"):
            out[f"DiD_fold_{st}"] = r4(did(rs, st))
            out[f"DiD_fold_{st}_ci"] = boot_ci(cl, lambda x, s=st: did(x, s))
        ob = [r["chg"]["opp_after_r"] / r["chg"]["opp_after_dec"] - r["fix"]["opp_after_r"] / r["fix"]["opp_after_dec"]
              for r in rs if r["chg"]["opp_after_dec"] and r["fix"]["opp_after_dec"]]
        out["opp_raise_after_changing_minus_fixed"] = r4(mean(ob))
        out["chips_from_o_after_changing_minus_fixed_bb"] = r4(mean(r["chg"]["chips_from_o_bb"] - r["fix"]["chips_from_o_bb"]
                                                                   for r in rs))
        out["chips_ci"] = boot_ci(cl, lambda x: mean(r["chg"]["chips_from_o_bb"] - r["fix"]["chips_from_o_bb"] for r in x))
        return out

    res = {"all": block(rows), "by_opponent": {}}
    for opp in sorted({r["opponent"] for r in rows}):
        res["by_opponent"][opp] = block([r for r in rows if r["opponent"] == opp])
    return res
