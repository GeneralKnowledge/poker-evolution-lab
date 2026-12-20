"""Kuhn poker and Leduc hold'em as explicit game trees.

Histories are tuples of ints. Chance actions are card ids and player actions are action ids, both numbered as in
OpenSpiel (kuhn_poker, leduc_poker) so a history replays identically in either implementation:
  Kuhn   cards 0..2 (J, Q, K); actions 0 = pass (check/fold), 1 = bet (bet/call); ante 1, bet 1.
  Leduc  cards 0..5, rank = card // 2 (J J Q Q K K); actions 0 = fold, 1 = call/check, 2 = raise; ante 1,
         raise 2 in round 1 and 4 in round 2, at most 2 raises per round; a pair with the board wins,
         otherwise the higher rank, equal ranks split.
Utilities are for player 0 (zero-sum, two players).
"""
from __future__ import annotations

CHANCE = -1
TERMINAL = -2


class Kuhn:
    name = "kuhn_poker"

    def initial(self):
        return ()

    def player(self, h):
        if len(h) < 2:
            return CHANCE
        if self._terminal(h[2:]):
            return TERMINAL
        return (len(h) - 2) % 2

    @staticmethod
    def _terminal(b):
        return b in ((0, 0), (1, 1), (1, 0), (0, 1, 1), (0, 1, 0))

    def chance_outcomes(self, h):
        left = [c for c in range(3) if c not in h]
        return [(c, 1.0 / len(left)) for c in left]

    def legal(self, h):
        return [0, 1]

    def infokey(self, h):
        p = self.player(h)
        return f"{h[p]}|" + "".join("pb"[a] for a in h[2:])

    def utility(self, h):
        c0, c1, b = h[0], h[1], h[2:]
        if b == (1, 0):
            return 1.0
        if b == (0, 1, 0):
            return -1.0
        stake = 2.0 if 1 in b else 1.0
        return stake if c0 > c1 else -stake


class Leduc:
    name = "leduc_poker"

    def initial(self):
        return ()

    @staticmethod
    def _parse(h):
        """Replay a history into its state (dict). Kinds: deal, act, deal_public, fold, showdown."""
        st = {"round": 1, "contrib": [1, 1], "raises": 0, "acts": [], "to_act": 0, "public": None,
              "pub_index": None, "folder": None, "kind": "deal" if len(h) < 2 else "act"}
        i = 2
        while i < len(h):
            if st["kind"] == "deal_public":
                st["public"], st["pub_index"] = h[i], i
                st["kind"] = "act"
                i += 1
                continue
            a, p = h[i], st["to_act"]
            i += 1
            c = st["contrib"]
            if a == 0:
                st["folder"], st["kind"] = p, "fold"
                break
            if a == 1:
                c[p] = c[1 - p]
            else:
                c[p] = c[1 - p] + (2 if st["round"] == 1 else 4)
                st["raises"] += 1
            st["acts"].append(a)
            st["to_act"] = 1 - p
            if a == 1 and len(st["acts"]) >= 2:  # check-check or call closes the round
                if st["round"] == 2:
                    st["kind"] = "showdown"
                    break
                st.update(round=2, raises=0, acts=[], to_act=0, kind="deal_public")
        return st

    def player(self, h):
        k = self._parse(h)
        if k["kind"] in ("deal", "deal_public"):
            return CHANCE
        if k["kind"] in ("fold", "showdown"):
            return TERMINAL
        return k["to_act"]

    def chance_outcomes(self, h):
        st = self._parse(h)
        dealt = set(h[:2]) | ({st["public"]} if st["public"] is not None else set())
        left = [c for c in range(6) if c not in dealt]
        return [(c, 1.0 / len(left)) for c in left]

    def legal(self, h):
        st = self._parse(h)
        p, c = st["to_act"], st["contrib"]
        out = [0] if c[1 - p] > c[p] else []
        out.append(1)
        if st["raises"] < 2:
            out.append(2)
        return out

    def infokey(self, h):
        st = self._parse(h)
        p = st["to_act"]
        acts = "".join("/" if i == st["pub_index"] else "fcr"[h[i]] for i in range(2, len(h)))
        pub = "" if st["public"] is None else str(st["public"] // 2)
        return f"{h[p] // 2}|{pub}|{acts}"

    def utility(self, h):
        st = self._parse(h)
        c = st["contrib"]
        if st["kind"] == "fold":
            return -float(c[0]) if st["folder"] == 0 else float(c[1])
        r0, r1, rb = h[0] // 2, h[1] // 2, st["public"] // 2
        s0 = (1 if r0 == rb else 0, r0)
        s1 = (1 if r1 == rb else 0, r1)
        if s0 == s1:
            return 0.0
        return float(c[1]) if s0 > s1 else -float(c[0])
