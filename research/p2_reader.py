"""P2.0/P2.1 (exploratory): do individual opponent models beat a population model on unseen opponents?

  gen    play sessions of known-parameter opponents and record only public hand results
  eval   fit shrinkage / decay / switch threshold on train sessions, evaluate online on unseen sessions

Train sessions: train seeds (>= 10000). Evaluation sessions: monitor seeds (exploratory). Held-out styles and
seeds are not used. Ground-truth parameters are stored for evaluation only; models never read them.

    python research/p2_reader.py gen train 24 3000 /home/user/p2/train.jsonl
    python research/p2_reader.py gen eval 24 3000 /home/user/p2/eval.jsonl
    python research/p2_reader.py eval /home/user/p2/train.jsonl /home/user/p2/eval.jsonl results/p2_reader.json
"""
import json
import math
import multiprocessing as mp
import random
import statistics
import sys
from collections import defaultdict

sys.path.insert(0, ".")

BINS = [(0, 20), (20, 100), (100, 200), (200, 500), (500, 2000), (2000, 10 ** 9)]


NONSTATIONARY_BY_DESIGN = ("baitswitch",)
CONFIRM_SEEDS = tuple(range(490, 498))  # recorded in experience/seeds.py
TUNE_PATTERNS = ("abrupt", "repeated")        # switching patterns seen when tuning
EVAL_PATTERNS = ("gradual", "abrupt_late", "repeated_fast")  # different patterns for evaluation
LEARNED = ["mathematical", "baitswitch", "showbluffer", "neural:training/checkpoints/ppo_s48.npz",
           "fallback:8090,router,results/fallback_router.json"]


def _make_switcher(pattern, rng, seed, hands):
    from poker.intel.opponents import PatternSwitcher, random_genome
    ga, gb = random_genome(rng), random_genome(rng)
    if pattern == "abrupt":
        kw = {"pattern": "abrupt", "at": rng.randint(300, 1500)}
    elif pattern == "repeated":
        kw = {"pattern": "repeated", "period": rng.randint(400, 800)}
    elif pattern == "gradual":
        kw = {"pattern": "gradual", "at": rng.randint(300, 1500), "ramp": rng.randint(100, 400)}
    elif pattern == "abrupt_late":
        kw = {"pattern": "abrupt", "at": rng.randint(1600, 2400)}
    else:  # repeated_fast
        kw = {"pattern": "repeated", "period": rng.randint(150, 300)}
    ag = PatternSwitcher(seed, ga, gb, **kw)
    return ag, {"type": "switcher", "genome_a": ga, "genome_b": gb, **kw, "pattern": pattern, "mechanism": kw["pattern"],
                "changes": ag.changes(hands)}


def _session(args):
    kind, idx, hands = args
    from poker.agents.genome import GenomeAgent
    from poker.environment.game import play_hand
    from poker.intel.opponents import random_genome
    from poker.intel.reader import decisions
    from tournaments.opponents import make
    from tournaments.runner import deck_for
    from tournaments.seating import rotations

    deck_off = 0
    if kind == "confirm":  # confirm seeds 490-497, 12 sub-sessions each (decks offset per sub-session)
        seed, deck_off = CONFIRM_SEEDS[idx // 12], (idx % 12) * 10_000
        rng = random.Random(f"p2-confirm-{seed}-{idx % 12}")
    else:
        seed = {"train": 20_100_000, "train3": 20_200_000, "eval": 7200}[kind] + idx
        rng = random.Random(seed * 7919)
    agents, meta = [], []
    for j in range(6):
        aseed = seed * 100 + j + deck_off
        if j < (3 if kind == "train" else 2):
            g = random_genome(rng)
            agents.append(GenomeAgent(aseed, g))
            meta.append({"type": "genome", "genome": g})
        elif kind == "train" or j < 4:
            pats = TUNE_PATTERNS if kind.startswith("train") else EVAL_PATTERNS
            ag, m = _make_switcher(pats[(idx + j) % len(pats)], rng, aseed, hands)
            agents.append(ag)
            meta.append(m)
        else:
            spec = LEARNED[(idx * 2 + j + (1 if kind == "train3" else 0)) % len(LEARNED)]
            agents.append(make(spec, aseed))
            meta.append({"type": spec})
    names = [f"s{idx}p{j}" for j in range(6)]
    out, h = [], 0
    for k in range(hands // 6):
        deck = deck_for(seed, k + deck_off)
        for i, ag in enumerate(agents):
            ag.rng.seed(seed * 1_000_003 + (k + deck_off) * 31 + i)
        for rot in rotations(6):
            captured = {}
            first = agents[rot[0]]
            orig = first.end_hand

            def grab(result, orig=orig):
                captured["r"] = result
                orig(result)

            first.end_hand = grab
            play_hand([agents[a] for a in rot], deck, players=[names[a] for a in rot], rng=random.Random(seed + k + deck_off))
            first.end_hand = orig
            out.append([h, [[d[0], list(d[1]), d[2]] for d in decisions(captured["r"])]])
            h += 1
    return {"session": idx, "kind": kind, "seed": seed, "players": dict(zip(names, meta)), "hands": out}


def gen(kind, n, hands, path):
    with mp.get_context("fork").Pool(4) as pool, open(path, "w") as f:
        for s in pool.imap_unordered(_session, [(kind, i, hands) for i in range(n)]):
            f.write(json.dumps(s) + "\n")
            print("session", s["session"], "hands", len(s["hands"]), flush=True)


def load(path):
    return [json.loads(l) for l in open(path)]


def _replay(sessions, models, on_pred=None, on_hand=None):
    """Online pass: for each decision, every model predicts, then all observe. Returns per-model log-loss rows."""
    from poker.intel.reader import ACTIONS  # noqa: F401
    for s in sessions:
        ms = models(s)
        for h, decs in s["hands"]:
            for player, ctx, a in decs:
                ctx = tuple(ctx)
                if on_pred:
                    on_pred(s, h, player, ctx, a, {k: m.predict(player, ctx) for k, m in ms.items() if k != "pop_frozen" or True})
                for k, m in ms.items():
                    if k != "pop_frozen":
                        m.observe(player, ctx, a)
            if on_hand:
                on_hand(s, h, ms)


def fit_population(train):
    from poker.intel.reader import PopulationModel
    pop = PopulationModel()
    for s in train:
        for h, decs in s["hands"]:
            for player, ctx, a in decs:
                pop.observe(player, tuple(ctx), a)
    return pop


def mean_ll(sessions, make_model):
    tot, n = 0.0, 0

    def on_pred(s, h, p, ctx, a, preds):
        nonlocal tot, n
        tot += -math.log(preds["m"][a])
        n += 1
    _replay(sessions, lambda s: {"m": make_model()}, on_pred)
    return tot / n


class Frozen:
    def __init__(self, pop):
        self.pop = pop

    def predict(self, p, ctx):
        return self.pop.predict(p, ctx)

    def observe(self, *a):
        pass


def _quiet_hands(meta, h):
    """True if player behaviour is not changing at hand h (non-switchers always; switchers before the first change)."""
    if meta.get("type") in NONSTATIONARY_BY_DESIGN:
        return False  # changes strategy by design with no ground-truth change times: neither quiet nor a scored change
    ch = meta.get("changes")
    return not ch or h < ch[0]


def _alarm_stats(sessions, make_det, alarm_fn, threshold):
    """Run a detector online; returns (false alarms per 1000 quiet player-hands, per-change delays by pattern)."""
    fa, quiet = 0, 0
    delays = defaultdict(list)
    missed = defaultdict(int)
    per_change = {}  # (session, player, change hand) -> delay or None
    for s in sessions:
        det = make_det()
        pending = {p: list(m.get("changes", [])) for p, m in s["players"].items()}
        for h, decs in s["hands"]:
            for player, ctx, a in decs:
                det.observe(player, tuple(ctx), a)
            for p, m in s["players"].items():
                q = _quiet_hands(m, h)
                quiet += q
                due = [c for c in pending[p] if c <= h]
                fired = alarm_fn(det, p) > threshold
                if fired:
                    if due:
                        delays[m["pattern"]].append(h - due[-1])
                        per_change[(s["session"], p, due[-1])] = h - due[-1]
                        pending[p] = [c for c in pending[p] if c > h]
                    elif q:
                        fa += 1
                    if hasattr(det, "reset"):
                        det.reset(p)
                # a change is missed once the next change arrives first
                if len(due) > 1:
                    missed[m["pattern"]] += len(due) - 1
                    for c in due[:-1]:
                        per_change[(s["session"], p, c)] = None
                    pending[p] = [due[-1]] + [c for c in pending[p] if c > h]
        for p, m in s["players"].items():
            if pending[p]:
                missed[m.get("pattern", "-")] += len(pending[p])
                for c in pending[p]:
                    per_change[(s["session"], p, c)] = None
    _alarm_stats.per_change = per_change
    return 1000 * fa / max(1, quiet), delays, missed


def evaluate(train_path, eval_path, out_path):
    from poker.intel.reader import ChangePointModel, IndividualModel, SwitchDetector
    train, ev = load(train_path), load(eval_path)
    half = len(train) // 2
    pop_fit = fit_population(train[:half])
    tune = train[half:]
    ks = {k: mean_ll(tune, lambda k=k: IndividualModel(pop_fit, k)) for k in (5, 10, 20, 50, 100)}
    k_best = min(ks, key=ks.get)
    ds = {d: mean_ll(tune, lambda d=d: IndividualModel(pop_fit, k_best, d)) for d in (1.0, 0.999, 0.998, 0.995, 0.99)}
    d_best = min(ds, key=ds.get)
    hs = {h: mean_ll(tune, lambda h=h: ChangePointModel(pop_fit, k_best, h)) for h in (1 / 300, 1 / 1000, 1 / 3000, 1 / 10000)}
    h_best = min(hs, key=hs.get)
    # detector thresholds: at most 1 false alarm per 1000 quiet player-hands on the tuning sessions
    def pick(make_det, fn, grid):
        for t in grid:
            fa, _, _ = _alarm_stats(tune, make_det, fn, t)
            if fa <= 1.0:
                return t, fa
        return grid[-1], fa
    lr_t, lr_fa = pick(lambda: SwitchDetector(pop_fit, k=k_best), lambda d, p: d.score(p), [2, 3, 4, 5, 6, 8, 10, 12, 16, 20])
    cp_t, cp_fa = pick(lambda: _CPDet(pop_fit, k_best, h_best), lambda d, p: d.m.recent_change(p, 40),
                       [0.02, 0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 0.99])
    pop = fit_population(train)

    rows = {}
    calib = {m: [] for m in ("pop", "ind", "dec", "cpd")}
    post = defaultdict(lambda: defaultdict(list))  # pattern -> model -> log-loss in the 100 hands after a change
    post_change = defaultdict(lambda: defaultdict(list))  # (session, player, change) -> model -> log-losses

    def on_pred(s, h, p, ctx, a, preds):
        ll = {m: -math.log(preds[m][a]) for m in preds}
        rows.setdefault((s["session"], p), []).append((h, ll))
        for m in calib:
            for x, q in preds[m].items():
                calib[m].append((q, 1.0 if x == a else 0.0))
        meta = s["players"][p]
        for c in meta.get("changes", []):
            if c <= h < c + 100:
                for m, v in ll.items():
                    post[meta["pattern"]][m].append(v)
                    post_change[(s["session"], p, c)][m].append(v)

    _replay(ev, lambda s: {"pop": Frozen(pop), "ind": IndividualModel(pop, k_best),
                           "dec": IndividualModel(pop, k_best, d_best), "cpd": ChangePointModel(pop, k_best, h_best)},
            on_pred)
    types = {(s["session"], p): (m.get("pattern") or m["type"]) for s in ev for p, m in s["players"].items()}
    out = {"status": "EXPLORATORY: monitor seeds 7200+, P2 round 2 (switchers in tuning, change-point model)",
           "tune_patterns": TUNE_PATTERNS, "eval_patterns": EVAL_PATTERNS,
           "tuned_on_train": {"k_shrink": k_best, "k_grid": ks, "decay": d_best, "decay_grid": ds,
                              "hazard": h_best, "hazard_grid": {str(k): v for k, v in hs.items()},
                              "lr_threshold": lr_t, "lr_false_alarms_tune": lr_fa,
                              "cpd_threshold": cp_t, "cpd_false_alarms_tune": cp_fa},
           "bins": {}, "by_type": {}, "after_change_logloss": {}, "calibration": {}, "detection": {},
           "per_change": {}}
    models = ("pop", "ind", "dec", "cpd")
    for lo, hi in BINS:
        b = {}
        per = {m: [] for m in models}
        for key, r in rows.items():
            sel = [x for x in r if lo <= x[0] < hi]
            if len(sel) < 5:
                continue
            for m in models:
                per[m].append(statistics.fmean(x[1][m] for x in sel))
        b["opponents"] = len(per["pop"])
        b["pop_logloss"] = statistics.fmean(per["pop"]) if per["pop"] else None
        for m in ("ind", "dec", "cpd"):
            d = [x - y for x, y in zip(per["pop"], per[m])]
            if len(d) > 1:
                mu, se = statistics.fmean(d), statistics.stdev(d) / math.sqrt(len(d))
                b[f"{m}_gain_vs_pop"] = {"mean": mu, "ci95": [mu - 1.96 * se, mu + 1.96 * se]}
        out["bins"][f"{lo}-{hi if hi < 10**9 else 'inf'}"] = b
    out["per_opponent"] = []
    for key, r in sorted(rows.items()):
        bb = {}
        for lo, hi in BINS:
            sel = [x for x in r if lo <= x[0] < hi]
            if len(sel) >= 5:
                bb[f"{lo}-{hi if hi < 10**9 else 'inf'}"] = {m: statistics.fmean(x[1][m] for x in sel) for m in models}
        out["per_opponent"].append([key[0], key[1], types[key], bb])
    for t in sorted(set(types.values())):
        sel = [x for key, r in rows.items() if types[key] == t for x in r]
        out["by_type"][t] = {m: statistics.fmean(x[1][m] for x in sel) for m in models}
    for pat, d in post.items():
        out["after_change_logloss"][pat] = {m: statistics.fmean(v) for m, v in d.items()}
    for m, pts in calib.items():
        bins = [[] for _ in range(10)]
        for q, y in pts:
            bins[min(9, int(q * 10))].append((q, y))
        out["calibration"][m] = {"ece": sum(len(b) * abs(statistics.fmean(q for q, _ in b) - statistics.fmean(y for _, y in b))
                                            for b in bins if b) / len(pts)}
    for name, make_det, fn, t in (("likelihood_ratio", lambda: SwitchDetector(pop, k=k_best), lambda d, p: d.score(p), lr_t),
                                  ("change_point", lambda: _CPDet(pop, k_best, h_best), lambda d, p: d.m.recent_change(p, 40), cp_t)):
        fa, delays, missed = _alarm_stats(ev, make_det, fn, t)
        per = {}
        for pat in sorted(set(delays) | set(missed)):
            dl = sorted(delays.get(pat, []))
            n = len(dl) + missed.get(pat, 0)
            per[pat] = {"changes": n, "detected": len(dl), "median_delay": statistics.median(dl) if dl else None,
                        "within_25": sum(x <= 25 for x in dl), "within_50": sum(x <= 50 for x in dl),
                        "within_100": sum(x <= 100 for x in dl)}
        out["detection"][name] = {"false_alarms_per_1000_quiet_player_hands": fa, "by_pattern": per}
        pats = {(s["session"], p): m.get("pattern") for s in ev for p, m in s["players"].items()}
        out["per_change"].setdefault(name, [[k[0], k[1], k[2], pats[(k[0], k[1])], d]
                                            for k, d in sorted(_alarm_stats.per_change.items())])
    out["post_change_logloss"] = [[k[0], k[1], k[2], types[(k[0], k[1])], {m: statistics.fmean(v) for m, v in d.items()}]
                                  for k, d in sorted(post_change.items())]
    json.dump(out, open(out_path, "w"), indent=1)
    print(json.dumps(out["tuned_on_train"], indent=0))
    for b, v in out["bins"].items():
        print(b, {k: (round(x["mean"], 3) if isinstance(x, dict) else x) for k, x in v.items()})
    print(json.dumps(out["after_change_logloss"]))
    print({m: round(v["ece"], 4) for m, v in out["calibration"].items()})
    print(json.dumps(out["detection"], indent=1))


class _CPDet:
    """Change-point model used as a detector: alarm on a high posterior of a recent change; reset = keep going."""

    def __init__(self, pop, k, h):
        from poker.intel.reader import ChangePointModel
        self.m = ChangePointModel(pop, k, h)

    def observe(self, p, ctx, a):
        self.m.observe(p, ctx, a)

    def reset(self, p):
        self.m.accept_change(p)


if __name__ == "__main__":
    if sys.argv[1] == "gen":
        gen(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5])
    else:
        evaluate(sys.argv[2], sys.argv[3], sys.argv[4])
