"""W2: an attacker's extra cost on a target over its cost on L1.1, paired by block (same seed, fields, deals).

Reads research/exploiter_sng.py outputs written with --keep-blocks on the same seed.

    PYTHONPATH=. python research/w2_extra_cost.py results/w2/exploit_384_e1b_hu_sc.json results/w2/exploit_384_w3swap_post_facing.json
"""
import json
import math
import sys


def mci(xs):
    n = len(xs)
    m = sum(xs) / n
    h = 1.96 * math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1) / n)
    return [round(m, 4), round(m - h, 4), round(m + h, 4)]


ref, tgt = (json.load(open(p)) for p in sys.argv[1:3])
assert ref["seed"] == tgt["seed"] and ref["blocks"] == tgt["blocks"]
print(f"seed {ref['seed']}, {ref['blocks']} blocks x fields {list(ref['fields'])}; {tgt['target']} vs {ref['target']}")
for x in ref["block_losses"]:
    for m in ("payout", "chips"):
        a, b = ref["block_losses"][x][m], tgt["block_losses"][x][m]
        print(f"  {x:10s} {m:6s} cost on L1.1 {mci(a)}  on target {mci(b)}  extra {mci([q - p for p, q in zip(a, b)])}")
