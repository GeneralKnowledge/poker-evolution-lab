"""Automatic pathology detection over recorded self-play tournaments (P7 step 3).

Every flag is an INVESTIGATION LEAD, not proof of a mistake (user, 22 Dec: "some unusual decisions are
correct"). A lead names the decision(s), the evidence, and a first guess at the kind of problem:

  strategic      the agent's own numbers were sensible; the rule that turned them into an action is the issue
  observational  the agent's belief about an opponent (range width, tendencies) was the issue
  computational  the agent's own estimate said one thing and it did another, or Monte Carlo noise straddles
                 the threshold
  unclear        not enough recorded reasoning to say

Self-play records contain every player's hole cards, so detectors may use them to describe what happened;
they never feed back into any agent.

Per-decision detectors (each lead points at one decision you can open in the viewer)
  allin_call_weak        called a pre-flop all-in with equity below the price even against a generous
                         (1.5x push/fold width) shoving range; post-flop: called an all-in with high card and
                         no draw at a price > 30%
  overfold_strong        folded a top-10% hand to a single non-all-in raise at a price <= 30%, or a set / two pair
                         using both hole cards post-flop facing a bet at a price <= 35%
  open_then_fold_short   at <= 15 bb raised (not all-in), then folded to a re-raise with >= 20% of its stack in
  ignores_evidence       called an opponent's pre-flop shove with a hand outside the top 15% after that
                         opponent had shown down >= 2 shoves, all from the top 15% (user's example)

Run-level detectors (patterns over many decisions; a lead lists example decisions)
  limping                enters >= 25% of first-in pots by limping (n >= 50 entered pots)
  size_tell              a post-flop bet-size bucket (n >= 30 shown down) is almost always value or almost
                         always air (<= 5% or >= 90% high card)
  contradiction          same pre-flop spot (hand class, position, facing, depth band, stage) gets both fold
                         and continue, >= 3 times each
  short_stack_spew       at 6-10 bb with >= 3 players behind, shoves a bottom-30% hand in >= 15% of first-in
                         spots (n >= 10)
  big_stack_passive      as a big stack (>= 1.8x average) on the bubble / in the money, raises first-in less
                         than half as often as elsewhere in the same position (n >= 30)
  wrong_target           bluffs (bet with high card, heads-up post-flop) one opponent >= 15 times with < 30%
                         success
  stage_blind            calls short-stack shoves with marginal hands (rank 0.6-0.9) as often on the bubble as
                         before it (n >= 15 each)
  no_adaptation          an opponent's aggression changed by >= 1.5x after a recorded switch, but the agent's
                         fold rate against it moved < 5 points (n >= 30 facing decisions each side)
"""
from __future__ import annotations

import random
from collections import defaultdict

from poker.agents.icm0 import position as shove_pos
from poker.agents.icm0 import shove_width
from poker.reads.regime import made_class
from poker.situation import action_order
from poker.strategy.cards import hand_class
from poker.strategy.equity import preflop_rank
from poker.strategy.ranges import equity_vs_ranges
from sng.engine import derive

NOTE = "investigation lead, not a proven mistake"
BOARD_N = {0: 0, 1: 3, 2: 4, 3: 5}
LATE = ("bubble", "itm")


def walk(hd: dict):
    """Per action k: (invested this hand by PokerKit index, street bets, stack behind) BEFORE the action,
    plus the actor's stack behind AFTER it (0 = it is all-in)."""
    m = len(hd["seats"])
    inv = [hd["antes"][i] + hd["blinds"][i] for i in range(m)]
    behind = [hd["stacks"][i] - inv[i] for i in range(m)]
    sb = list(hd["blinds"])
    street = 0
    for k, (st, seat, kind, amt) in enumerate(hd["actions"]):
        if st != street:
            street, sb = st, [0] * m
        before = (list(inv), list(sb), list(behind))
        if kind == "r":
            put = min(behind[seat], amt - sb[seat])
        elif kind == "c":
            put = min(behind[seat], max(0, max(sb) - sb[seat]))
        else:
            put = 0
        inv[seat] += put
        sb[seat] += put
        behind[seat] -= put
        yield k, before, behind[seat]


def strong_own(hole, board) -> bool:
    """A set, or two pair made with both hole cards: strength the board does not give everyone."""
    br = [c[0] for c in board]
    a, b = hole[0][0], hole[1][0]
    if a == b:
        return a in br
    return a in br and b in br


def _why(d):
    w = d.get("why") or {}
    return w if isinstance(w, dict) else {}


def _diag_from_why(d, own_call_right: bool) -> str:
    """own_call_right: did the agent's own numbers support the action it took?"""
    w = _why(d)
    if "eq" not in w:
        return "unclear"
    req = w.get("eq_needed_icm", w.get("req"))
    if req is None:
        return "unclear"
    if abs(w["eq"] - req) < 0.04:
        return "computational"
    return "observational" if own_call_right else "computational"


class Detector:
    def __init__(self, samples: int = 400, examples: int = 5):
        self.samples = samples
        self.k_examples = examples
        self.leads: list[dict] = []
        self.acc = defaultdict(lambda: defaultdict(float))  # (detector, key) -> counters
        self.ex = defaultdict(list)  # (detector, key) -> example refs
        self.n_records = 0
        self.n_decisions = 0

    # ------------------------------------------------------------------
    def _ref(self, rec, d):
        return {"seed": rec["seed"], "t": rec["t"], "rotation": rec["rotation"], "h": d["h"], "k": d["k"]}

    def _lead(self, det, rec, d, severity, evidence, diagnosis, what):
        e = d["e"]
        self.leads.append({"detector": det, "scope": "decision", "spec": rec["lineup"][e], "entrant": e,
                           "ref": self._ref(rec, d), "severity": round(float(severity), 3), "what": what,
                           "evidence": evidence, "diagnosis": diagnosis, "note": NOTE})

    def _example(self, key, rec, d, extra=None):
        if len(self.ex[key]) < self.k_examples:
            self.ex[key].append({**self._ref(rec, d), **(extra or {})})

    # ------------------------------------------------------------------
    def scan(self, rec: dict) -> None:
        self.n_records += 1
        hist = rec["history"]
        lineup = rec["lineup"]
        hands = {hd["h"]: hd for hd in hist["hands"]}
        flow = {h: list(walk(hd)) for h, hd in hands.items()}
        rng = random.Random(derive("p7-detect/1", rec["seed"], rec["t"], rec["rotation"]))
        shown_shoves = defaultdict(list)  # opponent entrant -> preflop ranks of shoves it showed down
        decs = rec["decisions"]
        by_hand = defaultdict(list)
        for d in decs:
            by_hand[d["h"]].append(d)
        sw_hands = self._switches(rec)
        for h in sorted(by_hand):
            hd = hands[h]
            m = len(hd["seats"])
            bb = hd["bb"]
            avg = sum(hd["stacks"]) / m
            ents = hd["entrants"]
            fl = flow[h]
            for d in by_hand[h]:
                self.n_decisions += 1
                seat, e, k = d["seat"], d["e"], d["k"]
                spec = lineup[e]
                hole = hd["hole"][seat]
                board = hd["board"][:BOARD_N[d["street"]]]
                kind, amt = d["action"]
                _k, (inv, sbets, behind), after = fl[k]
                acts_before = hd["actions"][:k]
                cont = kind in ("c", "r")
                if d["street"] == 0:
                    rank = preflop_rank(hole)
                    pre = [a for a in acts_before if a[0] == 0]
                    raises = [a for a in pre if a[2] == "r"]
                    my_raises = [a for a in raises if a[1] == seat]
                    voluntary = [a for a in pre if a[2] in ("c", "r") and a[1] != seat]
                    facing = "allin" if d["facing_allin"] else ("open" if not raises else f"raise{min(len(raises), 2)}")
                    # ---------------- allin_call_weak (pre-flop, lone shover)
                    if d["facing_allin"] and kind == "c" and len(raises) >= 1:
                        sh = raises[-1][1]
                        sh_bb = hd["stacks"][sh] / bb
                        w = min(1.0, 1.5 * shove_width(sh_bb, shove_pos(sh, m)))
                        others = [a for a in voluntary if a[1] != sh]
                        req = d["to_call"] / max(1, d["pot"] + d["to_call"])
                        if not others:
                            eq = equity_vs_ranges(hole, [], [w], self.samples, rng)
                            if eq < req - 0.05:
                                w_ = _why(d)
                                own = w_.get("eq") is not None and w_.get("eq") >= w_.get("eq_needed_icm", w_.get("req", 1))
                                self._lead("allin_call_weak", rec, d, (req - eq) * d["to_call"] / bb,
                                           {"hand": hand_class(hole), "shover_bb": round(sh_bb, 1),
                                            "generous_width": round(w, 3), "eq_vs_generous": round(eq, 3),
                                            "price": round(req, 3), "call_bb": round(d["to_call"] / bb, 1),
                                            "agent_eq": w_.get("eq"), "agent_needed": w_.get("eq_needed_icm", w_.get("req"))},
                                           _diag_from_why(d, own),
                                           f"called a {sh_bb:.1f} bb shove with {hand_class(hole)}: {eq:.0%} vs a generous "
                                           f"range, price {req:.0%}")
                        # ---------------- ignores_evidence
                        opp = ents[sh]
                        prior = shown_shoves[opp]
                        if len(prior) >= 2 and min(prior) >= 0.85 and rank < 0.85:
                            self._lead("ignores_evidence", rec, d, len(prior),
                                       {"hand": hand_class(hole), "rank": round(rank, 3), "opponent": lineup[opp],
                                        "opponent_entrant": opp, "shown_shove_ranks": [round(x, 3) for x in prior]},
                                       _diag_from_why(d, True) if "eq" in _why(d) else "observational",
                                       f"called {lineup[opp]}'s shove with {hand_class(hole)} after it had shown "
                                       f"{len(prior)} shoves, all top-15%")
                        if hd["stacks"][seat] / bb <= 15 and 0.6 <= rank < 0.9 and not others:
                            grp = "late" if d["stage"] in LATE else "early" if d["stage"] in ("early", "middle") else None
                            if grp:
                                self.acc[("stage_blind", spec)][grp + "_n"] += 1
                                self.acc[("stage_blind", spec)][grp + "_call"] += 1
                    elif d["facing_allin"] and kind == "f" and len(raises) >= 1 and hd["stacks"][seat] / bb <= 15:
                        sh = raises[-1][1]
                        others = [a for a in voluntary if a[1] != sh]
                        if 0.6 <= rank < 0.9 and not others:
                            grp = "late" if d["stage"] in LATE else "early" if d["stage"] in ("early", "middle") else None
                            if grp:
                                self.acc[("stage_blind", spec)][grp + "_n"] += 1
                    # ---------------- overfold_strong (pre-flop)
                    if kind == "f" and not d["facing_allin"] and len(raises) == 1 and rank >= 0.90 and d["pot_odds"] <= 0.30:
                        w_ = _why(d)
                        own = w_.get("eq") is not None and w_.get("eq") >= w_.get("req", 1)
                        self._lead("overfold_strong", rec, d, rank * d["pot"] / bb,
                                   {"hand": hand_class(hole), "rank": round(rank, 3), "price": d["pot_odds"],
                                    "agent_eq": w_.get("eq"), "agent_req": w_.get("req"), "why": w_.get("why")},
                                   _diag_from_why(d, not own),
                                   f"folded {hand_class(hole)} (top {1 - rank:.0%}) to one raise at a {d['pot_odds']:.0%} price")
                    # ---------------- open_then_fold_short
                    if kind == "f" and my_raises and after > 0 and d["start_bb"] <= 15 \
                            and inv[seat] >= 0.2 * hd["stacks"][seat]:
                        self._lead("open_then_fold_short", rec, d, inv[seat] / bb,
                                   {"hand": hand_class(hole), "start_bb": d["start_bb"], "invested_bb": round(inv[seat] / bb, 2),
                                    "share_of_stack": round(inv[seat] / hd["stacks"][seat], 3)},
                                   "strategic", f"raised at {d['start_bb']:.1f} bb, then folded with "
                                                f"{inv[seat] / hd['stacks'][seat]:.0%} of its stack in")
                    # ---------------- run-level accumulators (pre-flop)
                    if not raises and d["pos"] != "BB":
                        a = self.acc[("limping", spec)]
                        if kind == "c":
                            a["limp"] += 1
                            self._example(("limping", spec), rec, d, {"hand": hand_class(hole)})
                        if kind == "r":
                            a["raise"] += 1
                        a["entered"] += kind != "f"
                        order = action_order(m, 0)
                        behind_n = len(order) - order.index(seat) - 1
                        if 6 <= d["start_bb"] <= 10 and behind_n >= 3:
                            s = self.acc[("short_stack_spew", spec)]
                            s["n"] += 1
                            if kind == "r" and after == 0 and rank < 0.3:
                                s["bad"] += 1
                                self._example(("short_stack_spew", spec), rec, d, {"hand": hand_class(hole), "bb": d["start_bb"]})
                        big = hd["stacks"][seat] >= 1.8 * avg
                        key = ("big_stack_passive", spec, d["pos"])
                        grp = "big_late" if big and d["stage"] in LATE else "other"
                        self.acc[key][grp + "_n"] += 1
                        self.acc[key][grp + "_r"] += kind == "r"
                    ckey = ("contradiction", spec, hand_class(hole), d["pos"], facing, d["band"], d["stage"])
                    c = self.acc[ckey]
                    c["cont" if cont else "fold"] += 1
                    w_ = _why(d)
                    if "eq" in w_ and "req" in w_:
                        c["near"] += abs(w_["eq"] - w_["req"]) < 0.04
                        c["with_eq"] += 1
                    if len(self.ex[ckey]) < 4:
                        self._example(ckey, rec, d, {"action": kind})
                else:
                    made = made_class(hole, board)
                    # ---------------- allin_call_weak (post-flop)
                    if d["facing_allin"] and kind == "c" and made == "weak" and d["pot_odds"] > 0.30:
                        w_ = _why(d)
                        own = w_.get("eq") is not None and w_.get("eq") >= w_.get("req", 1)
                        self._lead("allin_call_weak", rec, d, d["pot_odds"] * d["to_call"] / bb,
                                   {"hand": " ".join(hole), "board": " ".join(board), "made": made,
                                    "price": d["pot_odds"], "agent_eq": w_.get("eq"), "agent_req": w_.get("req")},
                                   _diag_from_why(d, own),
                                   f"called an all-in with high card at a {d['pot_odds']:.0%} price")
                    # ---------------- overfold_strong (post-flop)
                    if kind == "f" and strong_own(hole, board) and d["pot_odds"] <= 0.35 and d["to_call"] > 0:
                        w_ = _why(d)
                        own = w_.get("eq") is not None and w_.get("eq") >= w_.get("req", 1)
                        self._lead("overfold_strong", rec, d, d["pot"] / bb,
                                   {"hand": " ".join(hole), "board": " ".join(board), "price": d["pot_odds"],
                                    "agent_eq": w_.get("eq"), "agent_req": w_.get("req"), "why": w_.get("why")},
                                   _diag_from_why(d, not own),
                                   f"folded a set or two pair (both hole cards) facing a bet at a {d['pot_odds']:.0%} price")
                    # ---------------- size_tell / wrong_target accumulators
                    if kind == "r" and d["to_call"] == 0:
                        frac = (amt - 0) / max(1, d["pot"])
                        bucket = "small" if frac < 0.6 else "medium" if frac <= 0.9 else "big"
                        if hd["showdown"][seat] and len(hd["board"]) == 5:
                            fin = made_class(hole, hd["board"])
                            s = self.acc[("size_tell", spec, bucket)]
                            s["n"] += 1
                            s["weak"] += fin == "weak"
                        if d["n_in_hand"] == 2 and made == "weak":
                            tgt = next((i for i in range(m) if i != seat and not any(
                                a[1] == i and a[2] == "f" for a in hd["actions"][:k])), None)
                            if tgt is not None:
                                nxt = next((a for a in hd["actions"][k + 1:] if a[1] == tgt), None)
                                key = ("wrong_target", spec, lineup[ents[tgt]])
                                self.acc[key]["n"] += 1
                                self.acc[key]["won"] += bool(nxt and nxt[2] == "f")
                                self._example(key, rec, d, {"hand": " ".join(hole), "board": " ".join(board)})
                # ---------------- no_adaptation accumulators
                if k > 0 and d["to_call"] > 0:
                    agg_seat = d["last_aggressor"]
                    if agg_seat is not None and agg_seat != seat:
                        opp = ents[agg_seat]
                        if opp in sw_hands:
                            side = self._side(sw_hands[opp], h)
                            if side:
                                key = ("no_adaptation", spec, lineup[opp])
                                self.acc[key][side + "_face"] += 1
                                self.acc[key][side + "_fold"] += kind == "f"
            # opponents' aggression around their switches, and shown shoves (after the hand)
            for i, e in enumerate(ents):
                if e in sw_hands:
                    side = self._side(sw_hands[e], h)
                    if side:
                        mine = [a for a in hd["actions"] if a[1] == i]
                        key = ("no_adaptation_opp", lineup[e])
                        self.acc[key][side + "_dec"] += len(mine)
                        self.acc[key][side + "_r"] += sum(1 for a in mine if a[2] == "r")
            for k, (_inv, _sb, _beh), after in fl:
                st, s_, kind, _amt = hd["actions"][k]
                if st == 0 and kind == "r" and after == 0 and hd["showdown"][s_]:
                    shown_shoves[ents[s_]].append(preflop_rank(hd["hole"][s_]))

    # ------------------------------------------------------------------
    @staticmethod
    def _switches(rec):
        """entrant -> first recorded behaviour switch at hand >= 10 (tournament hand number), if any."""
        out = {}
        for e, tr in enumerate(rec["truth"]):
            sw = tr.get("switch_log") or []
            hands = [s[0] for s in sw if isinstance(s, (list, tuple)) and s and isinstance(s[0], int) and s[0] >= 10]
            if hands:
                out[e] = hands[0]
        return out

    @staticmethod
    def _side(own_hand_no, h):
        # switch_log hand numbers count the opponent's own hands; in a single table that equals the
        # tournament hand number while it is alive, which is when it acts.
        return "before" if h < own_hand_no else "after" if h >= own_hand_no + 3 else None

    # ------------------------------------------------------------------
    def finish(self) -> dict:
        run = []
        acc = self.acc

        def add(det, key, sev, evidence, diagnosis, what):
            run.append({"detector": det, "scope": "pattern", "spec": key[1], "severity": round(float(sev), 3),
                        "what": what, "evidence": evidence, "diagnosis": diagnosis,
                        "examples": self.ex.get(key, []), "note": NOTE})

        for key, a in list(acc.items()):
            det = key[0]
            if det == "limping" and a["entered"] >= 50 and a["limp"] / a["entered"] >= 0.25:
                add(det, key, a["limp"] / a["entered"], dict(a), "strategic",
                    f"limps {a['limp'] / a['entered']:.0%} of the first-in pots it enters")
            elif det == "short_stack_spew" and a["n"] >= 10 and a["bad"] / a["n"] >= 0.15:
                add(det, key, a["bad"] / a["n"], dict(a), "strategic",
                    f"shoves a bottom-30% hand in {a['bad'] / a['n']:.0%} of 6-10 bb first-in spots with 3+ behind")
            elif det == "size_tell" and a["n"] >= 30 and (a["weak"] / a["n"] <= 0.05 or a["weak"] / a["n"] >= 0.9):
                add(det, (det, key[1]), a["n"], {"bucket": key[2], **dict(a)}, "strategic",
                    f"{key[2]} bets shown down: {a['weak'] / a['n']:.0%} high card (n={int(a['n'])}): size reveals hand")
            elif det == "wrong_target" and a["n"] >= 15 and a["won"] / a["n"] < 0.3:
                add(det, key, a["n"], {"target": key[2], **dict(a)}, "observational",
                    f"bluffed {key[2]} {int(a['n'])} times heads-up, succeeded {a['won'] / a['n']:.0%}")
            elif det == "contradiction" and a["fold"] >= 3 and a["cont"] >= 3:
                near = a["near"] / a["with_eq"] if a["with_eq"] else None
                add(det, key, min(a["fold"], a["cont"]),
                    {"hand": key[2], "pos": key[3], "facing": key[4], "band": key[5], "stage": key[6],
                     "fold": a["fold"], "continue": a["cont"], "share_near_threshold": near},
                    "computational" if near is not None and near >= 0.5 else "strategic",
                    f"{key[2]} {key[3]} facing {key[4]} at {key[5]} bb ({key[6]}): folded {int(a['fold'])}, "
                    f"continued {int(a['cont'])}")
            elif det == "big_stack_passive":
                if a["big_late_n"] >= 30 and a["other_n"] >= 30:
                    rb, ro = a["big_late_r"] / a["big_late_n"], a["other_r"] / a["other_n"]
                    if ro > 0 and rb < 0.5 * ro:
                        add(det, key, ro - rb, {"pos": key[2], **dict(a)}, "strategic",
                            f"as a big stack late raises first-in {rb:.0%} from {key[2]} vs {ro:.0%} otherwise")
            elif det == "stage_blind":
                if a["late_n"] >= 15 and a["early_n"] >= 15:
                    cl, ce = a["late_call"] / a["late_n"], a["early_call"] / a["early_n"]
                    if cl >= ce:
                        add(det, key, cl - ce + 0.01, dict(a), "strategic",
                            f"calls marginal short-stack shoves {cl:.0%} on the bubble/ITM vs {ce:.0%} before it")
            elif det == "no_adaptation":
                o = acc.get(("no_adaptation_opp", key[2]))
                if o and a["before_face"] >= 30 and a["after_face"] >= 30 and o["before_dec"] and o["after_dec"]:
                    ab, aa = o["before_r"] / o["before_dec"], o["after_r"] / o["after_dec"]
                    fb, fa = a["before_fold"] / a["before_face"], a["after_fold"] / a["after_face"]
                    ratio = aa / ab if ab else float("inf")
                    if (ratio >= 1.5 or ratio <= 1 / 1.5) and abs(fa - fb) < 0.05:
                        add(det, key, abs(ratio - 1), {"opponent": key[2], "opp_raise_rate_before": round(ab, 3),
                                                       "opp_raise_rate_after": round(aa, 3), "fold_before": round(fb, 3),
                                                       "fold_after": round(fa, 3), **dict(a)}, "observational",
                            f"{key[2]} raised {ab:.0%} -> {aa:.0%} of its decisions after its switch; fold rate "
                            f"against it {fb:.0%} -> {fa:.0%}")
        leads = sorted(self.leads, key=lambda x: -x["severity"]) + sorted(run, key=lambda x: -x["severity"])
        counts = defaultdict(lambda: defaultdict(int))
        for ld in leads:
            counts[ld["spec"]][ld["detector"]] += 1
        adaptation = []
        for key, a in acc.items():
            if key[0] == "no_adaptation":
                o = acc.get(("no_adaptation_opp", key[2]), {})
                adaptation.append({"agent": key[1], "opponent": key[2],
                                   **{k: a[k] for k in ("before_face", "before_fold", "after_face", "after_fold")},
                                   **{f"opp_{k}": o.get(k, 0) for k in ("before_dec", "before_r", "after_dec", "after_r")}})
        return {"records": self.n_records, "decisions": self.n_decisions, "leads": leads,
                "counts": {k: dict(v) for k, v in counts.items()}, "adaptation": adaptation,
                "detectors_note": "every flag is an investigation lead, not a proven mistake"}


def detect(records) -> dict:
    d = Detector()
    for rec in records:
        d.scan(rec)
    return d.finish()
