"""How much of the TRUE exploitability does a sample-based learned exploiter (the ABR idea) find in Leduc?
Targets with known exact best-response values (our exact BR, cross-checked against OpenSpiel). The exploiter only
plays sampled hands against the frozen target (no tree access), learns a softmax policy over infosets by policy
gradient with a baseline (one-hot features = the tabular analogue of our PPO exploiter), and is then scored EXACTLY
against the target. Reported: found gain / exact best-response gain, per target and budget, both seats averaged."""
import json, math, os, random, sys
sys.path.insert(0, os.environ.get("PEL_P3", "."))
from poker.cfr.games import Leduc, CHANCE, TERMINAL
from poker.cfr.exploit import best_response_value, expected_value, uniform_policy, exploitability
from poker.cfr.solvers import CFR
from poker.cfr.openspiel_check import openspiel_exploitability

G = Leduc()
WARM = '--warm' in sys.argv


def value_vs(policy_target, policy_me, me):
    """Exact value for seat `me` playing policy_me against policy_target."""
    mix = {}
    def rec(h):
        p = G.player(h)
        if p == TERMINAL:
            return
        if p == CHANCE:
            for a, _ in G.chance_outcomes(h):
                rec(h + (a,))
            return
        k = G.infokey(h)
        mix[k] = (policy_me if p == me else policy_target)[k]
        for a in G.legal(h):
            rec(h + (a,))
    rec(G.initial())
    v = expected_value(G, mix)
    return v if me == 0 else -v


def sample_hand(target, logits, me, rng, traj):
    h = G.initial()
    while True:
        p = G.player(h)
        if p == TERMINAL:
            u = G.utility(h)
            return u if me == 0 else -u
        if p == CHANCE:
            outs = G.chance_outcomes(h)
            r, acc = rng.random(), 0.0
            for a, pr in outs:
                acc += pr
                if r <= acc:
                    break
            h = h + (a,)
            continue
        k, legal = G.infokey(h), G.legal(h)
        if p == me:
            z = logits.setdefault(k, {a: 0.0 for a in legal})
            mx = max(z.values()); e = {a: math.exp(z[a] - mx) for a in legal}; s = sum(e.values())
            pi = {a: e[a] / s for a in legal}
            r, acc = rng.random(), 0.0
            for a in legal:
                acc += pi[a]
                if r <= acc:
                    break
            traj.append((k, a, pi))
        else:
            pi = target[k]
            r, acc = rng.random(), 0.0
            for a in legal:
                acc += pi.get(a, 0.0)
                if r <= acc:
                    break
        h = h + (a,)


def learn_exploiter(target, me, hands, seed, lr=0.05, batch=64, warm=False):
    rng = random.Random(seed)
    logits, base = {}, 0.0
    if warm:
        logits = {k: {a: math.log(max(p, 1e-6)) for a, p in pi.items()} for k, pi in target.items()}
    done = 0
    while done < hands:
        grads = {}
        for _ in range(batch):
            traj = []
            ret = sample_hand(target, logits, me, rng, traj)
            base += 0.01 * (ret - base)
            adv = ret - base
            for k, a, pi in traj:
                g = grads.setdefault(k, {b: 0.0 for b in pi})
                for b in pi:
                    g[b] += adv * ((1.0 if b == a else 0.0) - pi[b])
        for k, g in grads.items():
            for b in g:
                logits[k][b] += lr * g[b] / batch
        done += batch
    pol = uniform_policy(G)
    for k, z in logits.items():
        mx = max(z.values()); e = {a: math.exp(z[a] - mx) for a in z}; s = sum(e.values())
        pol[k] = {a: e[a] / s for a in z}
    return pol


targets = {"uniform": uniform_policy(G)}
cfr = CFR(G, plus=True); done = 0
for n in (3, 30, 300):
    while done < n:
        cfr.iterate(); done += 1
    targets[f"cfr+{n}"] = cfr.average_policy()

res = {}
for name, tgt in targets.items():
    ex = exploitability(G, tgt)
    row = {"exact_exploitability": ex, "openspiel_exploitability": openspiel_exploitability(G, tgt)}
    # gain = value of exploiter minus value the target gets against itself in that seat (the paired 'edge')
    for budget in (2_000, 20_000, 200_000):
        found, exact = [], []
        for me in (0, 1):
            br = best_response_value(G, tgt, me)
            self_v = value_vs(tgt, tgt, me)
            ex_pol = learn_exploiter(tgt, me, budget, seed=17 + me, warm=WARM)
            found.append(value_vs(tgt, ex_pol, me) - self_v)
            exact.append(br - self_v)
        row[f"budget_{budget}"] = {"found_edge": sum(found) / 2, "exact_edge": sum(exact) / 2,
                                   "share_found": (sum(found) / sum(exact)) if sum(exact) > 1e-12 else None}
        print(name, budget, row[f"budget_{budget}"], flush=True)
    res[name] = row
json.dump(res, open("study/external/results/abr_leduc%s.json" % ("_warm" if WARM else ""), "w"), indent=1)
