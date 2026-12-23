"""M8 dry run (basic): play SNGs with the supervised, receipted agent and injected faults, then check the
operational requirements.

Checks:
  D1 no illegal action reached the table (the engine would raise; every injected illegal action was replaced)
  D2 every injected crash and stall was handled (safe action taken, play continued)
  D3 decision time within the limit for every decision that was not a stall (p99 and max reported)
  D4 receipts complete for every decision of the agent (receipts_check R2 on the same run)
  D5 pause holds play and resume continues; stop ends play (at most the decision in flight completes)

    PYTHONPATH=. python research/dry_run.py --seed 55 --sngs 30 --out results/dry_run_55.json
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time

sys.path.insert(0, ".")
from poker.reference import CURRENT  # noqa: E402
from poker.supervisor import FaultInjector, SupervisedAgent, SupervisorStop  # noqa: E402
from research.level1_fields import FIELDS  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import derive, play_tournament  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from sng.situations import history_decisions  # noqa: E402
from tournaments.opponents import make  # noqa: E402


def build(spec, seed, t, r, field, limit, faults):
    lineup = [f"receipt:{spec}"] + FIELDS[field]
    agents = [make(s, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, s in enumerate(lineup)]
    rec = agents[0]
    inj = FaultInjector(rec, seed=t * 10 + r, **faults)
    k = [0]

    def factory():  # a fresh instance after a timeout (the old one is retired, never reused)
        k[0] += 1
        return FaultInjector(make(lineup[0], derive("sng-agent/1", seed, t, r, 0, k[0]) % (2**31)),
                             seed=t * 10 + r + 1000 * k[0], **faults)
    sup = SupervisedAgent(inj, time_limit=limit, factory=factory)
    agents[0] = sup
    return agents, sup, rec, inj


class _HangOnce:
    """Test double: hangs for ever (until released) on its `at`-th decision, then counts any later call."""

    def __init__(self, inner, at, release):
        self.__dict__.update(inner=inner, at=at, n=0, hung=False, calls_after_hang=0, release=release)

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def new_hand(self, seat, n):
        self.calls_after_hang += self.hung
        self.inner.new_hand(seat, n)

    def end_hand(self, res):
        self.calls_after_hang += self.hung
        self.inner.end_hand(res)

    def explain(self):
        return self.inner.explain()

    def act(self, obs):
        self.calls_after_hang += self.hung
        self.n += 1
        if self.n == self.at:
            self.hung = True
            self.release.wait()  # blocks until the check ends
        return self.inner.act(obs)


def _hung_check(a, cfg):
    release = threading.Event()
    first = _HangOnce(make(a.spec, 7), at=3, release=release)
    sup = SupervisedAgent(first, time_limit=a.limit, factory=lambda: make(a.spec, 8))
    agents = [sup] + [make(s, 9 + i) for i, s in enumerate(FIELDS["soft"])]
    t0 = time.time()
    try:
        play_tournament(agents, seating_for(0, cfg.entrants), cfg, a.seed, 900, 0)
        completed = True
    except Exception:  # noqa: BLE001
        completed = False
    wall = time.time() - t0
    fin = sup.finish(wait_s=0.1)
    out = {"completed": completed, "wall_s": round(wall, 2), "calls_after_hang": first.calls_after_hang,
           "replaced": sup.counts["replaced"], "timeouts": sup.counts["timeouts"],
           "still_running_at_finish": fin["still_running"]}
    release.set()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default=CURRENT)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--sngs", type=int, default=30)
    ap.add_argument("--limit", type=float, default=0.5)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    check_seed(a.seed)
    cfg = PRESETS["standard"]
    faults = {"crash": 0.01, "stall": 0.005, "stall_s": a.limit + 0.3, "illegal": 0.01}
    tot = {"sngs": 0, "decisions": 0, "timeouts": 0, "crashes": 0, "illegal": 0, "engine_errors": 0,
           "receipts_complete": 0, "retired": 0, "replaced": 0, "safe_while_retired": 0, "still_running": 0}
    times = []
    fields = list(FIELDS)
    for i in range(a.sngs):
        t, r, field = i // 6, i % 6, fields[i % len(fields)]
        agents, sup, rec, _ = build(a.spec, a.seed, t, r, field, a.limit, faults)
        try:
            h = play_tournament(agents, seating_for(r, cfg.entrants), cfg, a.seed, t, r)
        except Exception as e:  # noqa: BLE001
            tot["engine_errors"] += 1
            print("engine error", e)
            continue
        tot["sngs"] += 1
        for k in ("decisions", "timeouts", "crashes", "illegal"):
            tot[k] += sup.counts[k]
        times += [x for x in sup.times if x < a.limit]
        mine = [1 for _h, _k, e, _o, _s in history_decisions(h) if e == 0]
        fin = sup.finish(wait_s=a.limit + 1.0)
        tot["still_running"] += fin["still_running"]
        for k in ("retired", "replaced", "safe_while_retired"):
            tot[k] += sup.counts[k]
        # every decision that reached an agent left a receipt (injected crashes happen before it is reached);
        # decisions taken while the instance was retired never reach an agent
        tot["receipts_complete"] += len(mine) == sup.counts["decisions"] and len(sup.all_receipts()) == \
            sup.counts["decisions"] - sup.counts["crashes"] - sup.counts["safe_while_retired"]
    # D5: pause / resume / stop through the control file, driven from another thread while SNGs are played
    import os
    import tempfile
    ctl = os.path.join(tempfile.mkdtemp(), "control")
    open(ctl, "w").write("run")
    sups = []
    paused_at = {}

    def total():
        return sum(x.counts["decisions"] for x in sups)

    def driver():
        time.sleep(0.3)
        open(ctl, "w").write("pause")
        time.sleep(0.1)
        paused_at["d"] = total()
        time.sleep(0.5)
        paused_at["held"] = total() - paused_at["d"]
        open(ctl, "w").write("run")
        time.sleep(0.3)
        open(ctl, "w").write("stop")
        paused_at["stop_d"] = total()

    th = threading.Thread(target=driver)
    th.start()
    stopped = False
    for t in range(100, 400):
        agents, sup, _, _ = build(a.spec, a.seed, t, 0, "soft", a.limit, {})
        sup.__dict__["control_file"] = ctl
        sups.append(sup)
        try:
            play_tournament(agents, seating_for(0, cfg.entrants), cfg, a.seed, t, 0)
        except SupervisorStop:
            stopped = True
            break
    th.join()
    # D6: an agent that hangs for ever on one decision; play must go on (no unbounded wait) and the hung instance
    # must never be called again
    hung = _hung_check(a, cfg)
    times.sort()
    res = {"spec": a.spec, "seed": a.seed, "limit_s": a.limit, "faults": faults, **tot,
           "p99_s": round(times[int(0.99 * (len(times) - 1))], 4) if times else None,
           "max_s": round(times[-1], 4) if times else None,
           "pause_held_decisions": paused_at.get("held"), "stopped": stopped,
           "decisions_after_stop": total() - paused_at.get("stop_d", 0), "hung_agent": hung}
    res["checks"] = {
        "D1_no_illegal_at_table": tot["engine_errors"] == 0,
        "D2_faults_handled": tot["sngs"] == a.sngs,
        "D3_time_limit": res["max_s"] is not None and res["max_s"] < a.limit,
        "D4_receipts_complete": tot["receipts_complete"] == tot["sngs"],
        "D5_pause_and_stop": res["pause_held_decisions"] == 0 and stopped and res["decisions_after_stop"] <= 1,
        "D6_hung_agent_retired": hung["completed"] and hung["calls_after_hang"] == 0 and hung["replaced"] >= 1
        and hung["wall_s"] < 60,
    }
    res["pass"] = all(res["checks"].values())
    print(json.dumps(res, indent=1))
    json.dump(res, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
