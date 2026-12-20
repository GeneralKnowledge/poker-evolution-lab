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

sys.path.insert(0, ".")

BINS = [(0, 20), (20, 100), (100, 200), (200, 500), (500, 2000), (2000, 10 ** 9)]


def _session(args):
    kind, idx, hands = args
    from poker.agents.genome import GenomeAgent
    from poker.environment.game import play_hand
    from poker.intel.opponents import Switcher, random_genome
    from poker.intel.reader import decisions
    from tournaments.opponents import make
    from tournaments.runner import deck_for
    from tournaments.seating import rotations

    seed = (20_000_000 if kind == "train" else 7100) + idx
    rng = random.Random(seed * 7919)
    agents, meta = [], []
    for j in range(6):
        aseed = seed * 100 + j
        if kind == "train" or j < 2:
            g = random_genome(rng)
            agents.append(GenomeAgent(aseed, g))
            meta.append({"type": "genome", "genome": g})
        elif j < 4:
            ga, gb, at = random_genome(rng), random_genome(rng), rng.randint(300, 1500)
            agents.append(Switcher(aseed, ga, gb, at))
            meta.append({"type": "switcher", "genome_a": ga, "genome_b": gb, "switch_at": at})
        else:
            spec = rng.choice(["mathematical", "baitswitch", "showbluffer", "neural:training/checkpoints/ppo_s48.npz"])
            agents.append(make(spec, aseed))
            meta.append({"type": spec})
    names = [f"s{idx}p{j}" for j in range(6)]
    out, h = [], 0
    for k in range(hands // 6):
        deck = deck_for(seed, k)
        for i, ag in enumerate(agents):
            ag.rng.seed(seed * 1_000_003 + k * 31 + i)
        for rot in rotations(6):
            res = []
            rec_players = [names[a] for a in rot]
            from poker.environment.observations import PublicResult  # noqa: F401
            captured = {}

            class _Tap:  # captures the PublicResult every agent receives
                def __init__(self, inner):
                    self.inner = inner

            # play_hand gives every agent the same PublicResult; wrap end_hand of seat 0's agent to capture it
            first = agents[rot[0]]
            orig = first.end_hand

            def grab(result, orig=orig):
                captured["r"] = result
                orig(result)

            first.end_hand = grab
            play_hand([agents[a] for a in rot], deck, players=rec_players, rng=random.Random(seed + k))
            first.end_hand = orig
            out.append([h, [list(d[0:1]) + [list(d[1]), d[2]] for d in decisions(captured["r"])]])
            h += 1
            del res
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


def evaluate(train_path, eval_path, out_path):
    from poker.intel.reader import IndividualModel, SwitchDetector
    train, ev = load(train_path), load(eval_path)
    half = len(train) // 2
    pop_fit = fit_population(train[:half])  # tune on the other half of train sessions
    tune = train[half:]
    k_grid = [2, 5, 10, 20, 50, 100]
    ks = {k: mean_ll(tune, lambda k=k: IndividualModel(pop_fit, k)) for k in k_grid}
    k_best = min(ks, key=ks.get)
    d_grid = [1.0, 0.999, 0.998, 0.995, 0.99]
    ds = {d: mean_ll(tune, lambda d=d: IndividualModel(pop_fit, k_best, d)) for d in d_grid}
    d_best = min(ds, key=ds.get)
    # switch threshold: false-alarm rate on train sessions (no switchers there) <= 1 per 1000 player-hands
    scores = []

    def on_hand_t(s, h, ms):
        if h % 10 == 0:
            for p in s["players"]:
                scores.append(ms["det"].score(p))
    _replay(tune, lambda s: {"det": SwitchDetector(pop_fit)}, on_hand=on_hand_t)
    scores.sort()
    thr = scores[int(0.99 * len(scores))] if scores else 12.0
    pop = fit_population(train)

    rows = {}  # (session, player) -> list of (seen hands, ll_pop, ll_ind, ll_dec)
    calib = {m: [] for m in ("pop", "ind", "dec")}

    def on_pred(s, h, p, ctx, a, preds):
        rows.setdefault((s["session"], p), []).append(
            (h, -math.log(preds["pop"][a]), -math.log(preds["ind"][a]), -math.log(preds["dec"][a])))
        for m in calib:
            for x, q in preds[m].items():
                calib[m].append((q, 1.0 if x == a else 0.0))

    class Frozen:
        def __init__(self, pop):
            self.pop = pop

        def predict(self, p, ctx):
            return self.pop.predict(p, ctx)

        def observe(self, *a):
            pass

    _replay(ev, lambda s: {"pop": Frozen(pop), "ind": IndividualModel(pop, k_best),
                           "dec": IndividualModel(pop, k_best, d_best)}, on_pred)
    types = {(s["session"], p): m["type"] for s in ev for p, m in s["players"].items()}
    out = {"status": "EXPLORATORY: monitor seeds 7100+, P2.0/P2.1 development run",
           "tuned_on_train": {"k_shrink": k_best, "k_grid_logloss": ks, "decay": d_best, "decay_grid_logloss": ds,
                              "switch_threshold_nats": thr},
           "bins": {}, "by_type": {}, "calibration": {}, "switch": {}}
    for lo, hi in BINS:
        diffs = {"ind": [], "dec": []}
        base = []
        for key, r in rows.items():
            sel = [x for x in r if lo <= x[0] < hi]
            if len(sel) < 5:
                continue
            base.append(statistics.fmean(x[1] for x in sel))
            diffs["ind"].append(statistics.fmean(x[1] - x[2] for x in sel))
            diffs["dec"].append(statistics.fmean(x[1] - x[3] for x in sel))
        b = {"opponents": len(base), "pop_logloss": statistics.fmean(base) if base else None}
        for m, d in diffs.items():
            if len(d) > 1:
                mu, se = statistics.fmean(d), statistics.stdev(d) / math.sqrt(len(d))
                b[f"{m}_gain_vs_pop"] = {"mean": mu, "ci95": [mu - 1.96 * se, mu + 1.96 * se]}
        out["bins"][f"{lo}-{hi if hi < 10**9 else 'inf'}"] = b
    for t in sorted(set(types.values())):
        sel = [x for key, r in rows.items() if types[key] == t for x in r]
        out["by_type"][t] = {m: statistics.fmean(x[i] for x in sel) for i, m in ((1, "pop"), (2, "ind"), (3, "dec"))}
    for m, pts in calib.items():
        bins = [[] for _ in range(10)]
        for q, y in pts:
            bins[min(9, int(q * 10))].append((q, y))
        ece = sum(len(b) * abs(statistics.fmean(q for q, _ in b) - statistics.fmean(y for _, y in b))
                  for b in bins if b) / len(pts)
        out["calibration"][m] = {"ece": ece, "reliability": [
            [statistics.fmean(q for q, _ in b), statistics.fmean(y for _, y in b), len(b)] for b in bins if b]}
    # switch detection on eval sessions
    delays, false_alarms, player_hands = [], 0, 0
    first_alarm = {}

    def on_hand_e(s, h, ms):
        nonlocal false_alarms, player_hands
        det = ms["det"]
        for p, m in s["players"].items():
            player_hands += 1
            if det.alarm(p):
                sw = m.get("switch_at")
                if sw is not None and h >= sw and (s["session"], p) not in first_alarm:
                    first_alarm[(s["session"], p)] = h - sw
                elif sw is None or h < sw:
                    false_alarms += 1
                det.reset(p)
    _replay(ev, lambda s: {"det": SwitchDetector(pop, threshold=thr)}, on_hand=on_hand_e)
    n_sw = sum(1 for s in ev for m in s["players"].values() if m["type"] == "switcher")
    delays = sorted(first_alarm.values())
    out["switch"] = {"switchers": n_sw, "detected": len(delays), "delay_hands": delays,
                     "median_delay": statistics.median(delays) if delays else None,
                     "false_alarms_per_1000_player_hands": 1000 * false_alarms / max(1, player_hands)}
    json.dump(out, open(out_path, "w"), indent=1)
    print(json.dumps({k: out[k] for k in ("tuned_on_train", "switch")}, indent=1))
    for b, v in out["bins"].items():
        print(b, v)
    print(out["by_type"])
    print({m: round(v["ece"], 4) for m, v in out["calibration"].items()})


if __name__ == "__main__":
    if sys.argv[1] == "gen":
        gen(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5])
    else:
        evaluate(sys.argv[2], sys.argv[3], sys.argv[4])
