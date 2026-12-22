"""3-player Kuhn and Leduc in OpenSpiel: CFR+ average policy NashConv over iterations (what a multiplayer
exploitability report looks like when the game is small enough to compute it exactly)."""
import json, time
import pyspiel
from open_spiel.python.algorithms import cfr, exploitability
out = {}
for name, its in (("kuhn_poker(players=3)", [10, 100, 1000, 3000]), ("leduc_poker(players=3)", [10, 50, 200])):
    g = pyspiel.load_game(name); s = cfr.CFRPlusSolver(g); done = 0; rows = []; t0 = time.time()
    for n in its:
        while done < n:
            s.evaluate_and_update_policy(); done += 1
        nc = exploitability.nash_conv(g, s.average_policy())
        rows.append({"it": n, "nash_conv": nc, "secs": round(time.time() - t0, 1)}); print(name, rows[-1], flush=True)
    out[name] = rows
json.dump(out, open("study/external/results/nashconv3p.json", "w"), indent=1)
