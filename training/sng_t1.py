"""SNG-T1: tournament neural policy on full trajectories, two reward arms (cloud CPU, small, instrumented).

Steps (all on train seeds >= 10,000; in-training checks on monitor seeds 3000-9999; nothing here is a gate):
  bc   behaviour-clone ICM0 in Sit & Gos: the policy starts as a copy of the current best tournament
       baseline (teacher provenance is written into the run directory)
  ppo  PPO from that same start with one of two rewards, everything else identical:
         --reward icm      each decision's return = change in own ICM equity over the hand (buy-ins)
         --reward payout   each decision's return = the tournament's final payout (buy-ins); the value head
                           is the baseline, so the advantage is payout minus predicted payout
       Summed over a tournament the ICM changes telescope to (payout - 1), so the two arms differ in
       credit assignment: ICM rewards the hand, payout waits for the end and trusts nothing but the result.

    python -m training.sng_t1 bc  --run training/runs/sng_bc --tournaments 1200
    python -m training.sng_t1 ppo --run training/runs/sng_icm --init training/runs/sng_bc/bc.pt --reward icm --minutes 40
"""
from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
import os
import random
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

# Training fixtures for Sit & Gos (dev pool only; SHARINGAN left out: it needs a 28 GB server)
FIXTURES = ["random", "station", "tight", "aggressive", "balanced", "mathematical", "icm0", "icm0_chips",
            "style:tight", "style:aggressive", "style:bluffer", "genome:call=-0.08,looseness=2.0"]
TRAIN_SEED0 = 20_000_000


def _discrete(obs, action, mask) -> int:
    """Map a teacher's action onto the policy's six actions (nearest legal raise size, log scale)."""
    from poker.agents.neural import FRACS
    from poker.environment.actions import FOLD, RAISE
    from poker.strategy import bet_sizing as bs
    if action.kind == FOLD:
        return 0 if mask[0] else 1
    if action.kind != RAISE:
        return 1
    if not obs.can_raise:
        return 1
    cands = {k: bs.raise_to(obs, f) for k, f in FRACS.items() if mask[k]}
    cands[5] = obs.max_raise_to
    amt = max(1, action.amount)
    return min(cands, key=lambda k: abs(math.log(max(1, cands[k]) / amt)))


def _teacher_recorder(seed, teacher_spec):
    from poker.agents.sng_neural import SNGNeuralAgent
    from poker.agents.neural import legal_mask
    from tournaments.opponents import make

    class Recorder(SNGNeuralAgent):
        name = "teacher_recorder"

        def __init__(self):
            super().__init__(seed, None, equity_samples=48)
            self.teacher = make(teacher_spec, seed)
            self.rows = []

        def new_hand(self, seat, n):
            super().new_hand(seat, n)
            self.teacher.new_hand(seat, n)

        def act(self, obs):
            x = self.features(obs)
            self.teacher.rng = self.rng
            act = self.teacher.act(obs)
            mask = legal_mask(obs)
            self.rows.append((x, mask, _discrete(obs, act, mask)))
            return act

        def end_hand(self, result):
            self.fb.end_hand(result)
            self.teacher.end_hand(result)

    return Recorder()


def _bc_actor(args):
    seed, n_tourn, teacher = args
    from sng.config import PRESETS
    from sng.engine import play_tournament
    from sng.runner import seating_for
    from tournaments.opponents import make
    rng = random.Random(seed)
    rows = []
    for t in range(n_tourn):
        n_rec = rng.choice([2, 3, 6])
        agents = [_teacher_recorder(seed * 100 + t * 7 + e, teacher) if e < n_rec else
                  make(rng.choice(FIXTURES), seed * 100 + t * 7 + e) for e in range(6)]
        play_tournament(agents, seating_for(rng.randrange(6), 6), PRESETS["standard"], seed, t, 0)
        for ag in agents[:n_rec]:
            rows += ag.rows
    X = np.stack([r[0] for r in rows]).astype(np.float32)
    M = np.stack([r[1] for r in rows])
    A = np.array([r[2] for r in rows], dtype=np.int64)
    return X, M, A


def cmd_bc(a):
    run = Path(a.run)
    run.mkdir(parents=True, exist_ok=True)
    pool = mp.get_context("fork").Pool(a.workers)
    t0 = time.time()
    per = max(1, a.tournaments // (a.workers * 4))
    jobs = [(TRAIN_SEED0 + j, per, a.teacher) for j in range(a.workers * 4)]
    outs = pool.map(_bc_actor, jobs)
    pool.close()
    X, M, A = (np.concatenate([o[i] for o in outs]) for i in range(3))
    t_data = time.time() - t0
    import torch
    from torch import nn

    from poker.agents.sng_neural import SNG_NAMES
    from .policy import PolicyNet
    torch.manual_seed(0)
    net = PolicyNet(d_in=len(SNG_NAMES))
    net.mu.copy_(torch.tensor(X.mean(0)))
    net.sd.copy_(torch.tensor(X.std(0) + 1e-3))
    net.feature_samples.fill_(48)
    n = len(X)
    idx = np.random.default_rng(0).permutation(n)
    va, tr = idx[: n // 10], idx[n // 10:]
    Xt, Mt, At = torch.tensor(X), torch.tensor(M), torch.tensor(A)
    opt = torch.optim.Adam(net.parameters(), lr=1e-3)
    log = []
    for ep in range(a.epochs):
        perm = torch.tensor(np.random.default_rng(ep).permutation(tr))
        for s in range(0, len(perm), 1024):
            b = perm[s:s + 1024]
            logits, _ = net(Xt[b], Mt[b])
            loss = nn.functional.cross_entropy(logits, At[b])
            opt.zero_grad()
            loss.backward()
            opt.step()
        with torch.no_grad():
            lv, _ = net(Xt[va], Mt[va])
            vl = nn.functional.cross_entropy(lv, At[va]).item()
            acc = (lv.argmax(-1) == At[va]).float().mean().item()
        log.append({"epoch": ep, "val_ce": round(vl, 4), "val_acc": round(acc, 4)})
        print(json.dumps(log[-1]), flush=True)
    torch.save(net.state_dict(), run / "bc.pt")
    net.save_npz(str(run / "bc.npz"))
    counts = np.bincount(A, minlength=6).tolist()
    meta = {"teacher": a.teacher, "teacher_provenance": "poker/agents/icm0.py (SNG-ICM0, PR 2)",
            "features": SNG_NAMES, "feature_samples": 48, "decisions": int(n), "action_counts": counts,
            "tournament_seeds": [TRAIN_SEED0, TRAIN_SEED0 + len(jobs) - 1], "data_seconds": round(t_data, 1),
            "epochs": log}
    json.dump(meta, open(run / "bc_meta.json", "w"), indent=1)
    print(json.dumps({k: v for k, v in meta.items() if k not in ("features", "epochs")}))


def _actor(args):
    weights, seed, n_tourn, history, reward = args[:5]
    vs = args[5] if len(args) > 5 else None
    from poker.agents.neural import load
    from poker.agents.sng_neural import SNGNeuralAgent
    from sng.config import PRESETS
    from sng.engine import play_tournament
    from sng.runner import seating_for
    from tournaments.opponents import make
    rng = random.Random(seed)
    cfg = PRESETS["standard"]
    rows = []
    stats = {"tournaments": 0, "hands": 0, "payout": 0.0, "icm_sum": 0.0, "secs": 0.0}
    t0 = time.time()
    for t in range(n_tourn):
        learner = SNGNeuralAgent(seed * 100 + t, weights, record=True)
        u = rng.random()
        if vs:  # exploiter mode: every other seat is the same frozen target (learned best response)
            agents = [learner] + [make(vs, seed * 100 + t + 60 + i) for i in range(5)]
            h = play_tournament(agents, seating_for(rng.randrange(6), 6), cfg, seed, t, 0)
            stats["tournaments"] += 1
            stats["hands"] += h["n_hands"]
            stats["payout"] += h["payout"][0]
            pay = h["payout"][0]
            for x, m, a, lp, v, d, _hn in learner.buffer:
                rows.append((x, m, a, lp, v, d if reward == "icm" else pay, d, pay))
            stats["icm_sum"] += sum({hn: d for *_, d, hn in learner.buffer}.values())
            continue
        if u < 0.35:
            second = SNGNeuralAgent(seed * 100 + t + 50, weights, record=True)
        elif history and u < 0.55:
            second = SNGNeuralAgent(seed * 100 + t + 50, load(rng.choice(history)), greedy=False)
        else:
            second = make(rng.choice(FIXTURES), seed * 100 + t + 50)
        agents = [learner, second] + [make(rng.choice(FIXTURES), seed * 100 + t + 60 + i) for i in range(4)]
        h = play_tournament(agents, seating_for(rng.randrange(6), 6), cfg, seed, t, 0)
        stats["tournaments"] += 1
        stats["hands"] += h["n_hands"]
        stats["payout"] += h["payout"][0]
        for e, ag in enumerate(agents[:2]):
            if not (isinstance(ag, SNGNeuralAgent) and ag.record):
                continue
            pay = h["payout"][e]
            for x, m, a, lp, v, d, _hn in ag.buffer:
                rows.append((x, m, a, lp, v, d if reward == "icm" else pay, d, pay))
            if e == 0:
                stats["icm_sum"] += sum({hn: d for *_, d, hn in ag.buffer}.values())  # once per hand
    stats["secs"] = time.time() - t0
    X = np.stack([r[0] for r in rows]).astype(np.float32)
    M = np.stack([r[1] for r in rows])
    A = np.array([r[2] for r in rows], dtype=np.int64)
    LP = np.array([r[3] for r in rows], dtype=np.float32)
    V = np.array([r[4] for r in rows], dtype=np.float32)
    R = np.array([r[5] for r in rows], dtype=np.float32)
    return X, M, A, LP, V, R, stats


def monitor(ckpt: str, seed: int, blocks: int) -> dict:
    """In-training check in a fresh process (no fork after torch): slot 0 vs ICM0, monitor seeds."""
    out = subprocess.run([sys.executable, "research/sng_t1_eval.py", "--monitor", "--seed", str(seed),
                          "--blocks", str(blocks), "--ckpt", ckpt], capture_output=True, text=True, timeout=3600)
    try:
        return json.loads(out.stdout.strip().splitlines()[-1])
    except Exception:
        return {"error": out.stderr[-500:]}


def cmd_ppo(a):
    run = Path(a.run)
    run.mkdir(parents=True, exist_ok=True)
    pool = mp.get_context("fork").Pool(a.workers)
    import torch

    from poker.agents.sng_neural import SNG_NAMES
    from .policy import PolicyNet
    from .ppo import ppo_update
    torch.set_num_threads(a.workers)
    torch.manual_seed(a.torch_seed)
    net = PolicyNet(d_in=len(SNG_NAMES))
    opt = torch.optim.Adam(net.parameters(), lr=a.lr)
    state_path = run / "state.pt"
    it, hands_total, history = 0, 0, []
    if state_path.exists():
        st = torch.load(state_path)
        net.load_state_dict(st["net"])
        opt.load_state_dict(st["opt"])
        it, hands_total, history = st["it"], st["hands"], st["history"]
        print(f"resumed at iteration {it}", flush=True)
    else:
        if a.init.endswith(".npz"):  # warm start from a frozen policy's exported weights
            d = np.load(a.init)
            T = lambda k: torch.tensor(d[k])
            sd = {"mu": T("mu"), "sd": T("sd"), "feature_samples": torch.tensor(int(d["feature_samples"]) if "feature_samples" in d.files else 0),
                  "l1.weight": T("W1").T.contiguous(), "l1.bias": T("b1"), "l2.weight": T("W2").T.contiguous(),
                  "l2.bias": T("b2"), "pi.weight": T("Wp").T.contiguous(), "pi.bias": T("bp"),
                  "v.weight": T("Wv").T.contiguous(), "v.bias": T("bv")}
            net.load_state_dict(sd)
        else:
            net.load_state_dict(torch.load(a.init))
        json.dump({"init": a.init, "reward": a.reward, "lr": a.lr, "tournaments_per_worker": a.tournaments,
                   "workers": a.workers, "fixtures": FIXTURES, "vs": a.vs, "rscale": 1.0, "torch_seed": a.torch_seed,
                   "seeds": f"train {TRAIN_SEED0 + 1_000_000} + it*1000 + worker; monitor {a.monitor_seed0} + it"},
                  open(run / "config.json", "w"), indent=1)
    log = open(run / "log.jsonl", "a")
    t_end = time.time() + a.minutes * 60
    while time.time() < t_end and (not a.iterations or it < a.iterations):
        it += 1
        w = net.export()
        t0 = time.time()
        seed_base = TRAIN_SEED0 + 1_000_000 + it * 1000
        jobs = [(w, seed_base + j, a.tournaments, history, a.reward, a.vs) for j in range(a.workers)]
        outs = pool.map(_actor, jobs)
        t_act = time.time() - t0
        data = [np.concatenate([o[i] for o in outs]) for i in range(6)]
        st = {k: sum(o[6][k] for o in outs) for k in outs[0][6]}
        hands_total += st["hands"]
        t1 = time.time()
        pg, vl, ent = ppo_update(net, opt, data, "cpu", rscale=1.0)
        acts = np.bincount(data[2], minlength=6) / len(data[2])
        row = {"it": it, "hands": hands_total, "decisions": int(len(data[0])), "actor_s": round(t_act, 1),
               "learner_s": round(time.time() - t1, 2), "train_payout": round(st["payout"] / st["tournaments"], 3),
               "train_icm_per_t": round(st["icm_sum"] / st["tournaments"], 3), "pg": round(pg, 4),
               "vloss": round(vl, 4), "entropy": round(ent, 3), "actions": [round(x, 3) for x in acts]}
        if it % a.save_every == 0:
            ck = str(run / f"it{it:04d}.npz")
            net.save_npz(ck)
            history = (history + [ck])[-8:]
            torch.save({"net": net.state_dict(), "opt": opt.state_dict(), "it": it, "hands": hands_total,
                        "history": history}, state_path)
            if a.monitor_every and it % a.monitor_every == 0:
                row["monitor"] = monitor(ck, a.monitor_seed0 + it, a.monitor_blocks)
        print(json.dumps(row), flush=True)
        log.write(json.dumps(row) + "\n")
        log.flush()
    net.save_npz(str(run / "last.npz"))
    torch.save({"net": net.state_dict(), "opt": opt.state_dict(), "it": it, "hands": hands_total,
                "history": history}, state_path)
    pool.close()


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bc")
    b.add_argument("--run", default="training/runs/sng_bc")
    b.add_argument("--teacher", default="icm0")
    b.add_argument("--tournaments", type=int, default=1200)
    b.add_argument("--epochs", type=int, default=12)
    b.add_argument("--workers", type=int, default=max(1, os.cpu_count() or 1))
    p = sub.add_parser("ppo")
    p.add_argument("--run", required=True)
    p.add_argument("--init", required=True)
    p.add_argument("--reward", choices=["icm", "payout"], required=True)
    p.add_argument("--minutes", type=float, default=40)
    p.add_argument("--iterations", type=int, default=0)
    p.add_argument("--tournaments", type=int, default=12, help="per worker per iteration")
    p.add_argument("--workers", type=int, default=max(1, os.cpu_count() or 1))
    p.add_argument("--lr", type=float, default=1e-4)
    p.add_argument("--vs", default=None, help="exploiter mode: all five other seats are this frozen agent spec")
    p.add_argument("--torch-seed", type=int, default=0)
    p.add_argument("--save-every", type=int, default=5)
    p.add_argument("--monitor-every", type=int, default=10)
    p.add_argument("--monitor-blocks", type=int, default=40)
    p.add_argument("--monitor-seed0", type=int, default=7000)
    a = ap.parse_args()
    {"bc": cmd_bc, "ppo": cmd_ppo}[a.cmd](a)


if __name__ == "__main__":
    main()
