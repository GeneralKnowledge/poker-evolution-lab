"""P0 decision-loss audit of the frozen reference L1.1 (`e1b_hu_sc`). Diagnostic only: nothing here changes L1.1.

For a stratified sample of L1.1's decisions in real six-player SNGs this records:

  chosen       the action L1.1 took, and what it believed at decision time (its receipt: stated equity a,
               required equity, modelled ranges)
  alternatives fold / check-call / min-raise / half-pot / pot / all-in (the legal, distinct ones)
  value        each alternative's value, from counterfactual rollouts of the rest of the hand
  error source a heuristic label (see `classify`)

Counterfactual rollouts. Every agent at the table is deep-copied at the start of the hand (before `new_hand`).
A rollout replays the hand with those copies: the recorded actions before the decision are forced (each agent
is still asked, so its internal state follows the hand, but its answer is overridden), the alternative is
forced at the decision, and from then on every agent plays its own policy. Every player's ACTUAL hole cards are
kept, the board already dealt is kept, the rest of the board is redrawn per rollout. Rollout j uses the same
runout and the same agent random seeds for every alternative (common random numbers), so differences between
alternatives are not runout luck. Value = chips won in the hand and the change in the hero's ICM equity at
the end of the hand (buy-ins), with the hero's later decisions in the hand made by L1.1 itself.
This uses hidden information (everyone's cards) for SCORING only; no agent ever sees it.

Regret is cross-fitted against the max-over-noisy-alternatives bias: the best alternative is picked on one
half of the rollouts and scored on the other half (and vice versa), so a decision with no real loss averages
to about zero rather than a positive number.

Equities (decisions with an L1.1 equity receipt): a stated (the receipt), b modelled (the same recorded ranges
recomputed with 2,000 draws), c true (against the opponents' actual holdings, 2,000 runouts). Same
decomposition as selfplay/investigate/equity.py on PR 27.

    python research/p0_loss_map.py run --seed 99 --blocks 4 --out results/p0/run99.jsonl.gz
    python research/p0_loss_map.py report results/p0/run99.jsonl.gz --out results/p0/loss_map_99.json
"""
from __future__ import annotations

import argparse
import copy
import gzip
import json
import math
import multiprocessing as mp
import os
import random
import sys
import time
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import sng.engine as engine  # noqa: E402
from poker.environment.actions import CALL, FOLD, RAISE, Action  # noqa: E402
from poker.strategy.cards import DECK  # noqa: E402
from poker.strategy.equity import preflop_percentile_table, showdown_equity  # noqa: E402
from poker.strategy.icm import icm  # noqa: E402
from poker.strategy.ranges import equity_vs_ranges  # noqa: E402
from research.level1_fields import FIELDS  # noqa: E402
from research.m5_fields import FIELDS_M5  # noqa: E402
from sng.config import PRESETS  # noqa: E402
from sng.engine import depth_band, derive  # noqa: E402
from sng.runner import check_seed, seating_for  # noqa: E402
from tournaments.opponents import make  # noqa: E402

HERO = "e1b_hu_sc"
POPULATIONS = {**FIELDS, "adv_mixed": FIELDS_M5["adv_mixed"], "adv_deceivers": FIELDS_M5["adv_deceivers"]}
_ORIG_PLAY_HAND = engine.play_hand
KIND = {"f": FOLD, "c": CALL, "r": RAISE}


class Tap:
    """Transparent wrapper on the hero: keeps each decision's observation, action and receipt for this hand."""

    def __init__(self, inner):
        self.__dict__.update(inner=inner, cur=[])

    def __getattr__(self, k):
        return getattr(self.inner, k)

    def __setattr__(self, k, v):
        setattr(self.inner, k, v)

    def new_hand(self, seat, n):
        self.__dict__["cur"] = []
        self.inner.new_hand(seat, n)

    def end_hand(self, res):
        self.inner.end_hand(res)

    def act(self, obs):
        a = self.inner.act(obs)
        try:
            why = self.inner.explain()
        except Exception:  # noqa: BLE001
            why = None
        self.cur.append((obs, a, why))
        return a


class _Picked(Exception):
    def __init__(self, action):
        super().__init__()
        self.action = action


class Replay:
    """Rollout seat: forces the recorded action at every earlier decision and `force` at decision `k`."""

    def __init__(self, inner, actions, k, force, hero_seat):
        self.inner, self.actions, self.k, self.force, self.hero_seat = inner, actions, k, force, hero_seat

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def new_hand(self, seat, n):
        self.inner.new_hand(seat, n)

    def end_hand(self, res):
        self.inner.end_hand(res)

    def act(self, obs):
        i = len(obs.history)
        if i > self.k:
            return self.inner.act(obs)
        if i == self.k and self.force is None:
            assert obs.seat == self.hero_seat
            raise _Picked(self.inner.act(obs))
        try:  # keep the agent's own per-hand state in step with the hand; its answer is overridden
            self.inner.act(obs)
        except Exception:  # noqa: BLE001
            pass
        if i == self.k:
            assert obs.seat == self.hero_seat
            return self.force
        s, seat, kind, amt = self.actions[i]
        assert seat == obs.seat, "replay out of step"
        return Action(KIND[kind], amt) if kind == "r" else Action(KIND[kind])


def alternatives(obs, chosen: Action) -> dict:
    alts = {}
    if obs.to_call > 0 and obs.can_fold:
        alts["fold"] = Action(FOLD)
    alts["call" if obs.to_call > 0 else "check"] = Action(CALL)
    if obs.can_raise:
        lo, hi = obs.min_raise_to, obs.max_raise_to
        after_call = obs.pot + obs.to_call
        cand = {"r_min": lo, "r_half": obs.my_bet + obs.to_call + after_call // 2,
                "r_pot": obs.my_bet + obs.to_call + after_call}
        if obs.street == 0 and obs.to_call <= obs.bb - (obs.my_bet or 0):  # first-in or limped: open sizes
            cand = {"r_min": lo, "open_2.5": int(2.5 * obs.bb), "open_3.5": int(3.5 * obs.bb)}
        seen = {hi}
        for name, amt in cand.items():
            amt = max(lo, min(hi, int(amt)))
            if amt not in seen:
                seen.add(amt)
                alts[name] = Action(RAISE, amt)
        alts["allin"] = Action(RAISE, hi)
    # the action actually taken, exactly (its size may differ from every grid size)
    if chosen.kind == RAISE and obs.can_raise:
        amt = max(obs.min_raise_to, min(obs.max_raise_to, int(chosen.amount)))
        match = [n for n, a in alts.items() if a.kind == RAISE and a.amount == amt]
        chosen_name = match[0] if match else "chosen_raise"
        if not match:
            alts["chosen_raise"] = Action(RAISE, amt)
    elif chosen.kind == FOLD and "fold" in alts:
        chosen_name = "fold"
    else:
        chosen_name = "call" if obs.to_call > 0 else "check"
    return alts, chosen_name


def _deck(hole: list, street: int, board: list, burns: list, rng) -> list:
    flat = [c for h in hole for c in h]
    known = []
    for s, (b, cards) in enumerate([(0, board[:3]), (1, board[3:4]), (2, board[4:5])], start=1):
        if street >= s:
            known += [burns[b]] + cards
    dead = set(flat) | set(known)
    rest = [c for c in DECK if c not in dead]
    rng.shuffle(rest)
    return flat + known + rest


def hand_end_equity(start: list, after: list, prizes: list) -> list:
    """Each in-hand player's prize equity (buy-ins) at the end of a hand.

    Survivors: ICM over the prizes still open to them. Players busted in this hand take the places just below the
    survivors, the smaller starting stack finishing worse and equal stacks sharing (the engine's rule).
    Before the hand every player in it is alive, so the same function with after = start gives the starting value.
    """
    m = len(start)
    live = [i for i in range(m) if after[i] > 0]
    out = [0.0] * m
    if live:
        eq = icm([after[i] for i in live], list(prizes[:len(live)]))
        for i, v in zip(live, eq):
            out[i] = v
    place = len(live)  # next place index (0-based) to hand out, best first
    busted = sorted((i for i in range(m) if after[i] <= 0), key=lambda i: -start[i])
    j = 0
    while j < len(busted):
        grp = [i for i in busted if start[i] == start[busted[j]]]
        pl = list(range(place, place + len(grp)))
        share = sum(prizes[p] if p < len(prizes) else 0.0 for p in pl) / len(grp)
        for i in grp:
            out[i] = share
        place += len(grp)
        j += len(grp)
    return out


def rollout_values(snaps, hero_seat, actions, k, alts, hand_kw, hole, street, board, burns, R, key, prizes_n):
    start = hand_kw["stacks"]
    prizes, entrants, buy_in = prizes_n
    e_before = hand_end_equity(start, start, prizes)[hero_seat]
    out = {name: [] for name in alts}
    for j in range(R):
        deck = _deck(hole, street, board, burns, random.Random(derive("p0-runout/1", *key, j)))
        for name, force in alts.items():
            copies = copy.deepcopy(snaps)
            for s, c in enumerate(copies):
                if getattr(c, "rng", None) is not None:
                    c.rng.seed(derive("p0-agent/1", *key, j, s))
            seats = [Replay(c, actions, k, force, hero_seat) for c in copies]
            kw = dict(hand_kw)
            kw.update(allin_samples=0, rng=random.Random(0))
            rec = _ORIG_PLAY_HAND(seats, deck, **kw)
            chips = rec.payoffs[hero_seat]
            after = [start[i] + rec.payoffs[i] for i in range(len(start))]
            e_after = hand_end_equity(start, after, prizes)[hero_seat]
            out[name].append((chips / hand_kw["bb"], (e_after - e_before) / buy_in))
    return out


def xfit_regret(vals: dict, chosen: str, idx: int) -> tuple[float, str]:
    """Cross-fitted regret on component idx (0 chips, 1 ICM): pick best on one half, score on the other."""
    R = len(vals[chosen])
    halves = [list(range(0, R, 2)), list(range(1, R, 2))]
    regs = []
    for a, b in ((0, 1), (1, 0)):
        best = max(vals, key=lambda n: sum(vals[n][j][idx] for j in halves[a]))
        regs.append(sum(vals[best][j][idx] - vals[chosen][j][idx] for j in halves[b]) / len(halves[b]))
    full_best = max(vals, key=lambda n: sum(v[idx] for v in vals[n]))
    return sum(regs) / 2, full_best


def paired_se(vals, a, b, idx):
    d = [x[idx] - y[idx] for x, y in zip(vals[a], vals[b])]
    m = sum(d) / len(d)
    v = sum((x - m) ** 2 for x in d) / max(1, len(d) - 1)
    return m, math.sqrt(v / len(d))


def decision_type(obs, facing_allin) -> str:
    if obs.street == 0:
        raised = any(e.kind == "r" for e in obs.history)
        if facing_allin:
            return "pre_facing_allin"
        if not raised:
            return "pre_first_in" if not any(e.kind == "c" for e in obs.history) or obs.to_call > 0 else "pre_limped"
        return "pre_facing_raise"
    if facing_allin:
        return "post_facing_allin"
    return "post_facing_bet" if obs.to_call > 0 else "post_check_option"


class Ctx:
    key = None  # (seed, t, rotation)
    lineup = None
    rate = 0.0
    R = 8
    rows = None
    seating = None


def classify(row) -> str:
    """Heuristic error-source label for a decision with positive regret (documented in the audit write-up)."""
    best, chosen = row["best_icm"], row["chosen"]
    rep = row.get("reask") or {}
    if rep and any(a == best for a in rep):
        return "randomness"
    eq = row.get("eq")
    if eq is not None and row.get("req") is not None and chosen in ("fold", "call") and best in ("fold", "call"):
        a, b, c, req = eq, row.get("eq_model"), row.get("eq_true"), row["req"]
        if (chosen == "call") != (a >= req):
            return "decision_threshold"
        if b is not None and (a >= req) != (b >= req):
            return "equity_estimate"
        return "opponent_model"
    if chosen not in ("fold", "call", "check") and best not in ("fold", "call", "check") and best != "allin" \
            and chosen != "allin":
        return "bet_sizing"
    if row["eff_bb"] <= 20 and row["street"] == 0:
        return "stack_context"
    if eq is not None and row.get("eq_true") is not None and abs(eq - row["eq_true"]) >= 0.10:
        return "opponent_model"
    return "decision_policy"


def _hooked(agents, deck, **kw):
    hero = next((i for i, a in enumerate(agents) if isinstance(a, Tap)), None)
    ctx = kw.get("context") or {}
    h = ctx.get("hand_no", -1)
    sel = hero is not None and random.Random(derive("p0-sel/1", *Ctx.key, h)).random() < Ctx.rate
    snaps = None
    if sel:
        snaps = [copy.deepcopy(a.inner if isinstance(a, Tap) else a) for a in agents]
    rec_deck = list(deck)
    rec = _ORIG_PLAY_HAND(agents, deck, **kw)
    if not sel:
        return rec
    tap = agents[hero]
    actions = [[e.street, e.seat, e.kind, e.amount] for e in rec.history]
    names = kw.get("players")
    hand_kw = {k: v for k, v in kw.items()}
    n = len(agents)
    for d, (obs, act, why) in enumerate(tap.cur):
        k = len(obs.history)
        facing_allin = obs.to_call > 0 and any(obs.stacks[i] == 0 and obs.active[i] for i in range(n) if i != hero)
        # stratified: every decision except plain preflop folds, which are kept at 20%
        plain_fold = obs.street == 0 and act.kind == FOLD and not facing_allin
        keep_p = 0.2 if plain_fold else 1.0
        dkey = (*Ctx.key, h, d)
        if random.Random(derive("p0-dec/1", *dkey)).random() >= keep_p:
            continue
        alts, chosen = alternatives(obs, act)
        if len(alts) < 2:
            continue
        t0 = time.time()
        vals = rollout_values(snaps, hero, actions, k, alts, {**hand_kw, "bb": kw["bb"]}, rec.hole, obs.street,
                              rec.board, rec.burns, Ctx.R, dkey,
                              (ctx["prizes"], ctx["entrants"], ctx.get("buy_in", 1.0)))
        secs = time.time() - t0
        reg_icm, best_icm = xfit_regret(vals, chosen, 1)
        reg_chips, best_chips = xfit_regret(vals, chosen, 0)
        live = [i for i in range(n) if obs.active[i] and i != hero]
        eff = min(obs.my_stack + obs.my_bet, max(obs.stacks[i] + obs.bets[i] for i in live)) / obs.bb if live else 0
        last_aggr = next((e.seat for e in reversed(obs.history) if e.kind == "r"), None)
        ents = Ctx.ents
        w = why if isinstance(why, dict) else {}
        row = {
            "seed": Ctx.key[0], "t": Ctx.key[1], "rotation": Ctx.key[2], "pop": Ctx.pop, "h": h, "d": d, "k": k,
            "street": obs.street, "n_seats": n, "n_in_hand": sum(obs.active), "pos": round(obs.position(), 3),
            "seat": hero, "button": obs.button, "stage": engine.stage_of(n, ctx["total_chips"] / n / obs.bb,
                                                                       sum(1 for p in ctx["prizes"] if p > 0)),
            "stack_bb": round((obs.my_stack + obs.my_bet) / obs.bb, 2), "eff_bb": round(eff, 2),
            "band": depth_band(eff), "pot_bb": round(obs.pot / obs.bb, 2), "to_call_bb": round(obs.to_call / obs.bb, 2),
            "facing_allin": facing_allin, "type": decision_type(obs, facing_allin),
            "opps": [Ctx.lineup[ents[i]] for i in live],
            "aggressor": Ctx.lineup[ents[last_aggr]] if last_aggr is not None and last_aggr != hero else None,
            "chosen": chosen, "chosen_amt": int(act.amount) if act.kind == RAISE else None,
            "alts": {nm: [round(sum(v[0] for v in vs) / len(vs), 3), round(sum(v[1] for v in vs) / len(vs), 5)]
                     for nm, vs in vals.items()},
            "regret_icm": round(reg_icm, 5), "regret_bb": round(reg_chips, 3),
            "actual_bb": round(rec.payoffs[hero] / obs.bb, 3), "best_icm": best_icm, "best_bb": best_chips, "weight": 1 / (keep_p * Ctx.rate), "secs": round(secs, 2),
        }
        m, se = paired_se(vals, best_icm, chosen, 1)
        row["gap_icm"], row["gap_icm_se"] = round(m, 5), round(se, 5)
        for f in ("eq", "req", "required", "need"):
            if f in w and isinstance(w[f], (int, float)):
                row["eq" if f == "eq" else "req"] = round(float(w[f]), 4)
        rng = random.Random(derive("p0-eq/1", *dkey))
        if "widths" in w and live:
            try:
                row["eq_model"] = round(equity_vs_ranges(obs.hole, obs.board, list(w["widths"]), 2000, rng,
                                                         keeps=list(w["keeps"]) if "keeps" in w else None), 4)
            except Exception:  # noqa: BLE001
                pass
        if live:
            holes = [rec.hole[i] if (obs.active[i]) else None for i in range(n)]
            row["eq_true"] = round(showdown_equity(holes, obs.board, 2000, rng)[hero], 4)
        # randomness: would L1.1 pick something else on the same observation with other random draws?
        if reg_icm > 0:
            asks = []
            for j in range(3):
                copies = copy.deepcopy(snaps)
                for s_, c in enumerate(copies):
                    if getattr(c, "rng", None) is not None:
                        c.rng.seed(derive("p0-reask/1", *dkey, j, s_))
                seats = [Replay(c, actions, k, None, hero) for c in copies]
                try:
                    _ORIG_PLAY_HAND(seats, list(rec_deck), **{**hand_kw, "allin_samples": 0, "rng": random.Random(0)})
                except _Picked as p_:
                    asks.append(alternatives(obs, p_.action)[1])
            row["reask"] = asks
        row["source"] = classify(row) if reg_icm > 0 else None
        Ctx.rows.append(row)
    return rec


def _job(args):
    pop, seed, t, R, rate, cfg_name = args
    preflop_percentile_table()
    engine.play_hand = _hooked
    cfg = PRESETS[cfg_name]
    lineup = [HERO] + POPULATIONS[pop]
    rows = []
    t0 = time.time()
    for r in range(cfg.entrants):
        seating = seating_for(r, cfg.entrants)
        agents = [make(spec, derive("sng-agent/1", seed, t, r, e) % (2**31)) for e, spec in enumerate(lineup)]
        agents[0] = Tap(agents[0])
        Ctx.key, Ctx.lineup, Ctx.pop, Ctx.R, Ctx.rate, Ctx.rows = (seed, t, r), lineup, pop, R, rate, []
        # entrant of each physical seat, in PokerKit order, is set per hand below via ents
        _play(agents, seating, cfg, seed, t, r)
        rows += Ctx.rows
    return pop, t, rows, time.time() - t0


def _play(agents, seating, cfg, seed, t, r):
    # play_tournament passes the in-hand agent list only; recover entrant ids per hand from the agent objects
    ids = {id(a): e for e, a in enumerate(agents)}
    orig = _hooked

    def hook(hand_agents, deck, **kw):
        Ctx.ents = [ids[id(a)] for a in hand_agents]
        return orig(hand_agents, deck, **kw)

    engine.play_hand = hook
    try:
        return engine.play_tournament(agents, seating, cfg, seed, t, r)
    finally:
        engine.play_hand = _hooked


def cmd_run(a):
    check_seed(a.seed)
    pops = a.pops.split(",") if a.pops else list(POPULATIONS)
    jobs = [(p, a.seed, t, a.R, a.rate, "standard") for t in range(a.blocks) for p in pops]
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    t0 = time.time()
    n = 0
    with gzip.open(a.out, "wt") as fh, mp.get_context("fork").Pool(a.workers) as pool:
        for done, (pop, t, rows, secs) in enumerate(pool.imap_unordered(_job, jobs), 1):
            for row in rows:
                fh.write(json.dumps(row, separators=(",", ":")) + "\n")
            fh.flush()
            n += len(rows)
            print(f"[{done}/{len(jobs)}] {pop} t={t} rows={len(rows)} {secs:.0f}s total_rows={n} "
                  f"elapsed={time.time() - t0:.0f}s", flush=True)


def _boot(rows, stat, reps=1000, seed=7):
    clusters = defaultdict(list)
    for r in rows:
        clusters[(r["pop"], r["t"], r["rotation"])].append(r)
    keys = sorted(clusters)
    rng = random.Random(seed)
    vals = []
    for _ in range(reps):
        sample = [r for _ in keys for r in clusters[keys[rng.randrange(len(keys))]]]
        vals.append(stat(sample))
    vals.sort()
    return [round(vals[int(0.025 * reps)], 5), round(vals[int(0.975 * reps) - 1], 5)]


NORM = {"check": "call", "call": "call", "fold": "fold", "allin": "allin", "r_min": "raise_small",
        "open_2.5": "raise_small", "r_half": "raise_small", "open_3.5": "raise_big", "r_pot": "raise_big",
        "chosen_raise": "raise_other"}


def _norm_vals(r):
    """Alternative values under normalised names (the chosen action keeps its own exact value as 'chosen')."""
    out = {}
    for nm, (bb, ic) in r["alts"].items():
        k = NORM.get(nm, nm)
        if k not in out:  # the first size of each family (grid order: smallest first)
            out[k] = (bb, ic)
    out["chosen"] = tuple(r["alts"][r["chosen"]])
    return out


def _group_gains(rows, keyf, n_sng, idx=1, min_n=5):
    """Policy-change gain per group, cross-fitted over tournaments.

    Within a group (defined by information-state features only), "always play alternative X instead of what L1.1
    chose" is a fixed counterfactual policy; its mean advantage over the chosen action, measured with the actual
    hole cards, is an unbiased estimate of that policy change's value (the actual holdings are a draw from the true
    posterior given the public information). The best X is picked on half of the tournaments and scored on the
    other half, both ways, so noise does not create gains. Per-decision "best alternative" regret, by contrast, uses
    the actual cards to choose and is only a clairvoyant ceiling.
    """
    clusters = sorted({(r["pop"], r["seed"], r["t"], r["rotation"]) for r in rows})
    half = {c: (hash(c) & 1) for c in clusters}
    rnd = random.Random(11)
    order = clusters[:]
    rnd.shuffle(order)
    half = {c: i % 2 for i, c in enumerate(order)}
    by = defaultdict(list)
    for r in rows:
        by[keyf(r)].append(r)
    out = {}
    for g, sub in by.items():
        if len(sub) < min_n:
            continue
        def adv(part):
            acc = defaultdict(lambda: [0.0, 0.0])
            for r in part:
                v = _norm_vals(r)
                for nm, val in v.items():
                    if nm == "chosen" or NORM.get(r["chosen"], r["chosen"]) == nm:
                        continue
                    acc[nm][0] += (val[idx] - v["chosen"][idx]) * r["weight"]
                    acc[nm][1] += r["weight"]
            return acc
        parts = [[r for r in sub if half[(r["pop"], r["seed"], r["t"], r["rotation"])] == h_] for h_ in (0, 1)]
        gain = 0.0
        picks = []
        for a_, b_ in ((0, 1), (1, 0)):
            A, B = adv(parts[a_]), adv(parts[b_])
            # whole-group switch: total advantage (missing alternative = no change on that decision)
            cand = {nm: s_ for nm, (s_, w_) in A.items()}
            best = max(cand, key=cand.get) if cand else None
            if best is None or cand[best] <= 0:
                picks.append("keep")
                continue
            picks.append(best)
            gain += B[best][0] if best in B else 0.0
        full = adv(sub)
        out[str(g)] = {"n": len(sub), "w": round(sum(r["weight"] for r in sub) / n_sng, 2),
                       "xfit_gain_per_sng": round(gain / n_sng, 5), "picks": picks,
                       "adv_per_sng": {nm: round(s_ / n_sng, 5) for nm, (s_, w_) in
                                       sorted(full.items(), key=lambda kv: -kv[1][0])}}
    return dict(sorted(out.items(), key=lambda kv: -kv[1]["xfit_gain_per_sng"]))


def _eq_decomp(rows, keyf):
    by = defaultdict(list)
    for r in rows:
        if r.get("eq") is not None and r.get("eq_true") is not None:
            by[keyf(r)].append(r)
    out = {}
    for g, sub in by.items():
        m = [r for r in sub if r.get("eq_model") is not None]
        f = lambda xs: round(sum(xs) / len(xs), 4) if xs else None  # noqa: E731
        out[str(g)] = {"n": len(sub), "stated_a": f([r["eq"] for r in sub]), "true_c": f([r["eq_true"] for r in sub]),
                       "a_minus_c": f([r["eq"] - r["eq_true"] for r in sub]),
                       "mc_abs_a_minus_b": f([abs(r["eq"] - r["eq_model"]) for r in m]),
                       "model_b_minus_c": f([r["eq_model"] - r["eq_true"] for r in m])}
    return dict(sorted(out.items(), key=lambda kv: -kv[1]["n"]))


def cmd_report(a):
    rows = []
    for p in a.paths:
        with gzip.open(p, "rt") as fh:
            rows += [json.loads(x) for x in fh]
    sngs = {(r["pop"], r["seed"], r["t"], r["rotation"]) for r in rows}
    n_sng = len(sngs)
    keys = {
        "type": lambda r: r["type"],
        "type_chosen": lambda r: (r["type"], NORM.get(r["chosen"], r["chosen"])),
        "type_chosen_stage": lambda r: (r["type"], NORM.get(r["chosen"], r["chosen"]), r["stage"]),
        "type_chosen_band": lambda r: (r["type"], NORM.get(r["chosen"], r["chosen"]), r["band"]),
        "type_chosen_aggressor": lambda r: (r["type"], NORM.get(r["chosen"], r["chosen"]), r["aggressor"] or "-"),
        "type_chosen_pop": lambda r: (r["type"], NORM.get(r["chosen"], r["chosen"]), r["pop"]),
        "street_nway": lambda r: (r["street"], min(r["n_in_hand"], 3)),
    }
    out = {"rows": len(rows), "sngs": n_sng, "pops": sorted({r["pop"] for r in rows}),
           "secs_per_decision": round(sum(r["secs"] for r in rows) / max(1, len(rows)), 2),
           "clairvoyant_ceiling_icm_per_sng": round(sum(r["regret_icm"] * r["weight"] for r in rows) / n_sng, 4),
           "note": "gains are ICM equity in buy-ins per SNG (payout units), cross-fitted; adv_per_sng is in-sample"}
    for nm, f in keys.items():
        out["gain_" + nm] = _group_gains(rows, f, n_sng)
        out["gain_" + nm + "_bb"] = _group_gains(rows, f, n_sng, idx=0)
    out["equity_by_type"] = _eq_decomp(rows, lambda r: r["type"])
    out["equity_by_type_aggressor"] = _eq_decomp(rows, lambda r: (r["type"], r["aggressor"] or "-"))
    out["equity_by_street"] = _eq_decomp(rows, lambda r: r["street"])
    with open(a.out, "w") as fh:
        json.dump(out, fh, indent=1)
    print({k: out[k] for k in ("rows", "sngs", "secs_per_decision", "clairvoyant_ceiling_icm_per_sng")})
    for nm in ("type", "type_chosen", "type_chosen_stage"):
        g = out["gain_" + nm]
        tot = sum(v["xfit_gain_per_sng"] for v in g.values())
        print(nm, "total xfit gain/SNG", round(tot, 4))
        for k_, v in list(g.items())[:8]:
            print("  ", k_, v["n"], v["xfit_gain_per_sng"], v["picks"], list(v["adv_per_sng"].items())[:3])


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--seed", type=int, required=True)
    r.add_argument("--blocks", type=int, default=2)
    r.add_argument("--pops", default="")
    r.add_argument("--R", type=int, default=8)
    r.add_argument("--rate", type=float, default=0.3, help="share of hero hands analysed")
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--out", required=True)
    p = sub.add_parser("report")
    p.add_argument("paths", nargs="+")
    p.add_argument("--out", required=True)
    a = ap.parse_args()
    {"run": cmd_run, "report": cmd_report}[a.cmd](a)


if __name__ == "__main__":
    main()
