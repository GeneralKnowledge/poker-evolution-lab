"""Supervisor for supervised real-table operation (grand plan M8), basic version.

`SupervisedAgent` wraps the agent that plays (normally `receipt:<spec>`), and every decision goes through it:

  control     a control file (or the pause() / resume() / stop() methods) holding "run", "pause" or "stop".
              pause: the next decision waits until "run" again (checked every 0.05 s); stop: the agent raises
              SupervisorStop before deciding, so the harness ends play at once without acting.
  time limit  the decision runs in a worker thread; if it takes longer than `time_limit` seconds, a safe legal
              action is taken instead (check if free, otherwise fold) and the event is counted.
  crashes     any exception inside the agent is caught and a safe legal action is taken instead (counted, with
              the error kept in `events`).
  legality    the agent's action is checked against the observation before it reaches the table (fold only when
              folding is allowed, raise only when raising is allowed and within [min, max]); an illegal action
              is replaced by the safe action (counted).
The supervisor never changes a legal, timely decision.
"""
from __future__ import annotations

import os
import threading
import time

from .environment.actions import CALL, FOLD, RAISE, Action


class SupervisorStop(Exception):
    """The supervisor asked play to stop."""


def safe_action(obs) -> Action:
    return Action(CALL) if obs.to_call == 0 or not obs.can_fold else Action(FOLD)


def legal(obs, a: Action) -> bool:
    if a.kind == FOLD:
        return obs.can_fold and obs.to_call > 0
    if a.kind == CALL:
        return True
    if a.kind == RAISE:
        return obs.can_raise and obs.min_raise_to <= a.amount <= obs.max_raise_to
    return False


class SupervisedAgent:
    def __init__(self, inner, control_file: str | None = None, time_limit: float = 2.0):
        self.__dict__.update(inner=inner, control_file=control_file, time_limit=time_limit, state="run",
                             pending=None, played=[], events=[], counts={"decisions": 0, "timeouts": 0, "crashes": 0, "illegal": 0,
                                                "paused_s": 0.0}, times=[])

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def __setattr__(self, k, v):
        setattr(self.inner, k, v)

    # control
    def pause(self):
        self.__dict__["state"] = "pause"

    def resume(self):
        self.__dict__["state"] = "run"

    def stop(self):
        self.__dict__["state"] = "stop"

    def _control(self) -> str:
        if self.control_file and os.path.exists(self.control_file):
            s = open(self.control_file).read().strip() or "run"
            self.__dict__["state"] = s
        return self.state

    def new_hand(self, seat, n):
        self.inner.new_hand(seat, n)

    def end_hand(self, res):
        self.inner.end_hand(res)

    def explain(self):
        return self.inner.explain()

    def act(self, obs) -> Action:
        if self.pending is not None:  # a timed-out decision still running: let it finish, discard its result
            self.pending.join()
            self.__dict__["pending"] = None
            self._mark_superseded()
        t_wait = time.time()
        while self._control() == "pause":
            time.sleep(0.05)
        self.counts["paused_s"] += time.time() - t_wait
        if self.state == "stop":
            raise SupervisorStop()
        box: dict = {}

        def run():
            try:
                box["a"] = self.inner.act(obs)
            except Exception as e:  # noqa: BLE001  (any agent failure becomes a safe action)
                box["e"] = e

        t0 = time.time()
        th = threading.Thread(target=run, daemon=True)
        th.start()
        th.join(self.time_limit)
        dt = time.time() - t0
        self.times.append(dt)
        self.counts["decisions"] += 1
        n_rec = len(getattr(self.inner, "receipts", []) or [])
        if th.is_alive():
            self.counts["timeouts"] += 1
            self.events.append(("timeout", round(dt, 3)))
            self.__dict__["pending"] = th
            self.__dict__["pending_rec"] = n_rec  # its receipt, when it lands, is marked superseded
            return self._play(obs, safe_action(obs), "timeout")
        if "e" in box:
            self.counts["crashes"] += 1
            self.events.append(("crash", f"{type(box['e']).__name__}: {box['e']}"[:200]))
            return self._play(obs, safe_action(obs), "crash")
        a = box["a"]
        if not legal(obs, a):
            self.counts["illegal"] += 1
            self.events.append(("illegal", repr(a)))
            self.__dict__["pending_rec"] = n_rec - 1
            self._mark_superseded()
            return self._play(obs, safe_action(obs), "illegal")
        return self._play(obs, a, "agent")

    def _play(self, obs, a, source):
        """Exactly one action per decision leaves the supervisor; this log says which and why."""
        self.played.append({"decision": self.counts["decisions"] - 1, "source": source, "kind": a.kind,
                            "amount": a.amount})
        return a

    def _mark_superseded(self):
        rec = getattr(self.inner, "receipts", None)
        k = self.__dict__.pop("pending_rec", None)
        if rec is not None and k is not None and 0 <= k < len(rec):
            rec[k]["superseded_by_supervisor"] = True

    def finish(self):
        """Call at the end of play: waits for a timed-out decision and marks its receipt."""
        if self.pending is not None:
            self.pending.join()
            self.__dict__["pending"] = None
            self._mark_superseded()


class FaultInjector:
    """Test double for dry runs: makes the wrapped agent crash or stall at given rates."""

    def __init__(self, inner, crash: float = 0.0, stall: float = 0.0, stall_s: float = 0.5, illegal: float = 0.0,
                 seed: int = 0):
        import random
        self.__dict__.update(inner=inner, crash=crash, stall=stall, stall_s=stall_s, illegal=illegal,
                             frng=random.Random(seed))

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def __setattr__(self, k, v):
        setattr(self.inner, k, v)

    def new_hand(self, seat, n):
        self.inner.new_hand(seat, n)

    def end_hand(self, res):
        self.inner.end_hand(res)

    def explain(self):
        return self.inner.explain()

    def act(self, obs):
        x = self.frng.random()
        if x < self.crash:
            raise RuntimeError("injected crash")
        if x < self.crash + self.stall:
            time.sleep(self.stall_s)
        a = self.inner.act(obs)
        if self.frng.random() < self.illegal:
            return Action(RAISE, obs.max_raise_to + 1000)
        return a
