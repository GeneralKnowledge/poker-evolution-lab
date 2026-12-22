"""Change detection v2 (milestone 4): one joint evidence score per player, from public actions only.

Audit (experiments/change_audit.md): per-stat z-tests on 15-hand windows sit barely above chance, tournament
stage triples false alarms, card luck is the main noise. v2 therefore:
- judges every observation against the rate EXPECTED IN ITS CONTEXT (stage x stack depth), fitted on stationary
  training players, so a stage change is not evidence of a player change;
- pools all four public stats (VPIP, pre-flop raise, fold to a post-flop bet, post-flop aggression) into one
  generalised likelihood-ratio score for "this player's recent play differs from their own earlier play",
  maximised over candidate change points in the last `horizon` hands (Gaussian approximation on residuals:
  for each stat, (R_before^2 / V_before + R_after^2 / V_after) - R_all^2 / V_all, summed);
- reports the score, the best change point and which stats moved. It says nothing about WHICH trait or state
  caused the change (user, 22 Dec 13:29: report behaviour change without claiming its cause).
After an alarm, evidence before the change point is dropped, so the read follows the new behaviour.
"""
from __future__ import annotations

STATS = ("vp", "pfr", "ftb", "agg")


class ChangeV2:
    def __init__(self, threshold: float, horizon: int = 60, step: int = 5, min_seg: int = 8, min_after: int = 10):
        self.threshold, self.horizon, self.step, self.min_seg, self.min_after = threshold, horizon, step, min_seg, min_after
        self.hand = 0
        self.start = 0
        # per stat: prefix sums by hand index of residual, variance, count
        self.pref = {s: [(0.0, 0.0, 0)] for s in STATS}
        self.alarms: list[dict] = []

    def add_hand(self, obs: dict[str, list[tuple[int, float]]]) -> dict | None:
        """obs[stat] = [(x, expected), ...] for this hand. Returns an alarm dict or None."""
        for s in STATS:
            r, v, n = self.pref[s][-1]
            for x, e in obs.get(s, []):
                r += x - e
                v += e * (1 - e)
                n += 1
            self.pref[s].append((r, v, n))
        self.hand += 1
        t = self.hand
        if t % self.step:
            return None
        best = None
        lo = max(self.start + self.min_seg, t - self.horizon)
        for c in range(lo, t - self.min_after + 1, self.step):
            score, moved = 0.0, {}
            for s in STATS:
                P = self.pref[s]
                R0, V0, N0 = P[self.start]
                Rc, Vc, Nc = P[c]
                Rt, Vt, Nt = P[t]
                rb, vb, nb = Rc - R0, Vc - V0, Nc - N0
                ra, va, na = Rt - Rc, Vt - Vc, Nt - Nc
                if nb < self.min_seg or na < self.min_seg or vb <= 0 or va <= 0:
                    continue
                g = rb * rb / vb + ra * ra / va - (rb + ra) ** 2 / (vb + va)
                score += g
                moved[s] = round(ra / na - rb / nb, 3)
            if best is None or score > best["score"]:
                best = {"score": score, "change_at": c, "moved": moved}
        if best and best["score"] > self.threshold:
            alarm = {"hand": t, **best}
            self.alarms.append(alarm)
            self.start = best["change_at"]
            return alarm
        return None
