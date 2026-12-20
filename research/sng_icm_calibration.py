"""ICM estimates vs realised payouts, from tournament histories.

At the start of every hand, each player's ICM equity (recorded as `icm_before`) is a forecast of its final
payout. Here the forecasts are binned and compared with what was actually paid, (a) for all players and
(b) for slot 0 (the subject) alone, by tournament stage. ICM ignores skill, blinds and position, so a gap
for everyone is ICM's own error; a gap for the subject alone is skill (or the lack of it).

    python research/sng_icm_calibration.py out.json file1.jsonl.gz [file2 ...]
"""
import gzip
import json
import math
import sys

BINS = [0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.01]


def ci(vals):
    n = len(vals)
    m = sum(vals) / n
    sd = math.sqrt(sum((v - m) ** 2 for v in vals) / max(1, n - 1))
    return m, 1.96 * sd / math.sqrt(n)


def main(out_path, paths):
    out = {}
    for p in paths:
        allp = {}  # (left, bin) -> [(icm, paid)]
        subj = {}  # stage -> [paid - icm at the first hand of that stage]
        with gzip.open(p, "rt") as f:
            for line in f:
                h = json.loads(line)
                seat_of = {e: s for s, e in enumerate(h["seating"])}
                first_of_stage = {}
                for hd in h["hands"]:
                    left = len(hd["seats"])
                    for e in hd["entrants"]:
                        est = hd["icm_before"][seat_of[e]]
                        b = next(i for i in range(len(BINS) - 1) if BINS[i] <= est < BINS[i + 1])
                        allp.setdefault((left, b), []).append((est, h["payout"][e]))
                    if 0 in hd["entrants"] and hd["stage"] not in first_of_stage:
                        first_of_stage[hd["stage"]] = hd["icm_before"][seat_of[0]]
                for st, est in first_of_stage.items():
                    subj.setdefault(st, []).append(h["payout"][0] - est)
        rows = []
        for (left, b), v in sorted(allp.items()):
            if len(v) < 200:
                continue
            m_est = sum(x for x, _ in v) / len(v)
            m_paid, half = ci([y for _, y in v])
            rows.append({"left": left, "icm_bin": [BINS[b], BINS[b + 1]], "n": len(v), "icm_mean": round(m_est, 3),
                         "paid_mean": round(m_paid, 3), "paid_ci95_half": round(half, 3)})
        sub = {st: dict(zip(("paid_minus_icm", "ci95_half"), map(lambda x: round(x, 3), ci(v))), n=len(v))
               for st, v in subj.items()}
        out[p.rsplit("/", 1)[-1]] = {"all_players": rows, "slot0_by_stage_entry": sub}
        print(p, json.dumps(sub))
    json.dump(out, open(out_path, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
