"""X3 descriptive: where the candidate first departs from L1.1 in each paired tournament (seed 9930 histories).

Reported only (prereg: belief-check frequency is reported, no pass mark). For each tournament the cards and seating
are identical, so hands match until the candidate first acts differently; we record that hand's street, what each
arm did, and whether the departure is a river check where L1.1 bet (the only intended change).
"""
import gzip, json, sys
from collections import Counter

def load(p):
    with gzip.open(p, "rt") as f:
        return [json.loads(l) for l in f]

def main(hist, seed, fields, out):
    rep = {}
    for fld in fields:
        C = load(f"{hist}/{seed}_{fld}_e1b_hu_rb.jsonl.gz")
        R = load(f"{hist}/{seed}_{fld}_e1b_hu_sc.jsonl.gz")
        kinds, n, hands = Counter(), 0, 0
        for c, r in zip(C, R):
            n += 1
            for hands_in, (hc, hr) in enumerate(zip(c["hands"], r["hands"])):
                hands += 1
                if hc["actions"] == hr["actions"]:
                    continue
                k = next(i for i, (a, b) in enumerate(zip(hc["actions"], hr["actions"])) if a != b) if any(a != b for a, b in zip(hc["actions"], hr["actions"])) else min(len(hc["actions"]), len(hr["actions"]))
                ac = hc["actions"][k] if k < len(hc["actions"]) else None
                ar = hr["actions"][k] if k < len(hr["actions"]) else None
                river_check = ac is not None and ar is not None and ac[0] == 3 and ac[2] == "c" and ar[2] == "r"
                kinds["river_check_for_bet" if river_check else "other"] += 1
                kinds["first_div_hand_sum"] += hands_in
                break
            else:
                kinds["never_diverged"] += 1
        rep[fld] = {"tournaments": n, **kinds}
        print(fld, rep[fld], flush=True)
    json.dump(rep, open(out, "w"), indent=1)

if __name__ == "__main__":
    from research.level1_fields import FIELDS
    main(sys.argv[1], int(sys.argv[2]), list(FIELDS), sys.argv[3])
