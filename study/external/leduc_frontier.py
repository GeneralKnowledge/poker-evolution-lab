"""Leduc safe-exploitation frontier, computed exactly.

Question: does a confidence-weighted blend of opponent MODELS (then best-responding) keep the safety of a strategy-level
constraint? Two families of hero strategies, both scored exactly in both seats:

  RNR(p)    restricted Nash response (Johanson, Zinkevich & Bowling 2007): CFR+ in a game where the opponent is the
            fixed model with probability p (chosen once, at the root) and a free best-responding player otherwise.
            p = 0 is equilibrium; p = 1 is the best response to the model. This is the strategy-level safety
            constraint (the frontier). DBR (Johanson & Bowling 2009) is a data-weighted variant of it.
  BLEND(c)  best response to the blended opponent model c * model + (1 - c) * equilibrium: the Leduc analogue of a
            confidence-weighted range blend fed into a best-responding decision rule.

Per strategy: gain = value against the TRUE opponent minus equilibrium's value against it (what exploitation earns);
exploitability = game value minus value against a best-responding opponent (what it can lose), averaged over seats.

Model conditions: 'accurate' (model = true opponent) and 'wrong' (model = a differently biased opponent).

    PEL_P3=../pel-p3 python3 study/external/leduc_frontier.py
"""
import json
import os
import sys
import time

sys.path.insert(0, os.environ.get("PEL_P3", "."))
from poker.cfr.exploit import best_response_value, expected_value, uniform_policy  # noqa: E402
from poker.cfr.games import CHANCE, TERMINAL, Leduc  # noqa: E402
from poker.cfr.solvers import CFR  # noqa: E402

G = Leduc()
ITERS = int(os.environ.get("ITERS", "1500"))


def build():
    """Flatten the tree once: nodes as (player, key, legal, children, chance probs, utility)."""
    nodes = []

    def rec(h):
        i = len(nodes)
        nodes.append(None)
        p = G.player(h)
        if p == TERMINAL:
            nodes[i] = (TERMINAL, None, None, None, None, G.utility(h))
        elif p == CHANCE:
            outs = G.chance_outcomes(h)
            nodes[i] = (CHANCE, None, None, [rec(h + (a,)) for a, _ in outs], [pr for _, pr in outs], None)
        else:
            legal = G.legal(h)
            nodes[i] = (p, G.infokey(h), legal, [rec(h + (a,)) for a in legal], None, None)
        return i

    rec(G.initial())
    return nodes


NODES = build()


def rnr(model, p, hero):
    """CFR+ (alternating, linear averaging) for the hero against {fixed model w.p. p, free opponent w.p. 1-p}."""
    reg_h, reg_f, avg_h = {}, {}, {}
    delta = {}  # regret increments of the current pass, applied after it (strategy fixed within a pass)

    def strat(reg, key, legal):
        r = reg.get(key)
        if r is None:
            return {a: 1.0 / len(legal) for a in legal}
        pos = {a: max(r[a], 0.0) for a in legal}
        s = sum(pos.values())
        return {a: pos[a] / s for a in legal} if s > 0 else {a: 1.0 / len(legal) for a in legal}

    def walk(i, rh, rfix, rfree, cr, upd_hero, t):
        """Returns (u_fix, u_free): hero utility below node i against each opponent type."""
        pl, key, legal, ch, probs, util = NODES[i]
        if pl == TERMINAL:
            u = util if hero == 0 else -util
            return u, u
        if pl == CHANCE:
            uf = ur = 0.0
            for c, pr in zip(ch, probs):
                a, b = walk(c, rh, rfix, rfree, cr * pr, upd_hero, t)
                uf += pr * a
                ur += pr * b
            return uf, ur
        if pl == hero:
            s = strat(reg_h, key, legal)
            vals = [walk(c, rh * s[a], rfix, rfree, cr, upd_hero, t) for a, c in zip(legal, ch)]
            uf = sum(s[a] * v[0] for a, v in zip(legal, vals))
            ur = sum(s[a] * v[1] for a, v in zip(legal, vals))
            if upd_hero:
                d = delta.setdefault(key, {a: 0.0 for a in legal})
                for a, v in zip(legal, vals):
                    d[a] += cr * (p * rfix * (v[0] - uf) + (1 - p) * rfree * (v[1] - ur))
                g = avg_h.setdefault(key, {a: 0.0 for a in legal})
                for a in legal:
                    g[a] += t * rh * s[a]
            return uf, ur
        m = model[key]
        s = strat(reg_f, key, legal)
        vals = [walk(c, rh, rfix * m.get(a, 0.0), rfree * s[a], cr, upd_hero, t) for a, c in zip(legal, ch)]
        uf = sum(m.get(a, 0.0) * v[0] for a, v in zip(legal, vals))
        ur = sum(s[a] * v[1] for a, v in zip(legal, vals))
        if not upd_hero:
            d = delta.setdefault(key, {a: 0.0 for a in legal})
            for a, v in zip(legal, vals):  # the free opponent minimises hero utility
                d[a] += cr * rh * (ur - v[1])
        return uf, ur

    def apply(reg):
        for key, d in delta.items():
            r = reg.setdefault(key, {a: 0.0 for a in d})
            for a, x in d.items():
                r[a] = max(r[a] + x, 0.0)
        delta.clear()

    for t in range(1, ITERS + 1):
        walk(0, 1.0, 1.0, 1.0, 1.0, True, t)
        apply(reg_h)
        walk(0, 1.0, 1.0, 1.0, 1.0, False, t)
        apply(reg_f)
    out = {}
    for key, g in avg_h.items():
        z = sum(g.values())
        out[key] = {a: (v / z if z > 0 else 1.0 / len(g)) for a, v in g.items()}
    return out


def hero_keys(hero):
    return {n[1] for n in NODES if n[0] == hero}


def combine(hero_pol, other_pol, hero):
    ks = hero_keys(hero)
    pol = dict(other_pol)
    for k in ks:
        pol[k] = hero_pol[k]
    return pol


def value(pol, hero):
    v = expected_value(G, pol)
    return v if hero == 0 else -v


def worst_case(hero_pol, hero):
    """Hero's value when the opponent best-responds to the hero's strategy."""
    filler = uniform_policy(G)
    pol = combine(hero_pol, filler, hero)
    return -best_response_value(G, pol, 1 - hero)


def best_response_to(model, hero):
    """Pure best response of `hero` to the opponent policy `model` (via a p = 1 RNR would be iterative; use exact)."""
    return rnr(model, 1.0, hero)


def bias(pol, fold_scale=1.0, raise_scale=1.0):
    """Opponent policy with fold (0) and raise (2) probabilities scaled, renormalised."""
    out = {}
    for k, d in pol.items():
        w = {a: q * (fold_scale if a == 0 else raise_scale if a == 2 else 1.0) for a, q in d.items()}
        z = sum(w.values())
        out[k] = {a: x / z for a, x in w.items()}
    return out


def mix(a, b, c):
    return {k: {x: c * a[k][x] + (1 - c) * b[k][x] for x in a[k]} for k in a}


if __name__ == "__main__":
    t0 = time.time()
    cfr = CFR(G, plus=True)
    for _ in range(2000):
        cfr.iterate()
    eq = cfr.average_policy()
    true_opp = bias(eq, fold_scale=0.3, raise_scale=0.5)          # calls too much, raises too little
    wrong = bias(eq, fold_scale=2.5, raise_scale=2.0)             # model says the opposite: folds and raises a lot
    models = {"accurate": true_opp, "wrong": wrong}
    gv = [value(eq, 0), value(eq, 1)]
    eq_vs_true = [value(combine(eq, true_opp, h), h) for h in (0, 1)]
    res = {"iters": ITERS, "game_value_by_seat": gv, "equilibrium_exploitability": sum(gv[h] - worst_case(eq, h) for h in (0, 1)) / 2,
           "conditions": {}}
    for cname, model in models.items():
        rows = []
        for fam, grid in (("RNR", (0.0, 0.1, 0.25, 0.5, 0.75, 0.9, 1.0)), ("BLEND", (0.0, 0.25, 0.5, 0.75, 1.0))):
            for x in grid:
                gain = loss = 0.0
                for h in (0, 1):
                    pol = rnr(model, x, h) if fam == "RNR" else rnr(mix(model, eq, x), 1.0, h)
                    gain += value(combine(pol, true_opp, h), h) - eq_vs_true[h]
                    loss += gv[h] - worst_case(pol, h)
                rows.append({"family": fam, "weight": x, "gain_vs_true": gain / 2, "exploitability": loss / 2})
                print(cname, rows[-1], round(time.time() - t0), flush=True)
        res["conditions"][cname] = rows
    os.makedirs("study/external/results", exist_ok=True)
    json.dump(res, open("study/external/results/leduc_frontier.json", "w"), indent=1)
