"""SNG-ICM0 decision charts on constructed tournament spots (PokerKit states, full tournament context).

Shows where ICM and chip EV agree and disagree: push/fold by position and effective stack, calls on the
bubble (medium stack vs chip leader, chip leader vs short stack), short-stack survival, heads-up.
Each cell = share of the 1326 starting combos that shove (or call), from the 169 hand classes.

    python research/sng_icm0_scenarios.py   # -> results/sng/icm0_scenarios.json and .md
"""
import json
import sys

sys.path.insert(0, ".")
from poker.agents.icm0 import ICM0Agent  # noqa: E402
from sng.scenarios import class_hands, decision_obs  # noqa: E402

TOP3 = (3.0, 1.8, 1.2, 0, 0, 0)


def share(util, stacks, hero, actions=None, prizes=TOP3, entrants=6, params=None):
    ag = ICM0Agent(1, utility=util, samples=150, params=params)
    act = tot = 0
    for _, h, c in class_hands():
        o = decision_obs(stacks, hero, h, actions=actions, prizes=prizes, entrants=entrants)
        tot += c
        act += c * (ag.act(o).kind in ("r", "c"))
    return round(100 * act / tot, 1)


def pair(stacks, hero, actions=None, prizes=TOP3):
    return {"chips": share("chips", stacks, hero, actions, prizes), "icm": share("icm", stacks, hero, actions, prizes)}


def main():
    out = {}
    # 1. Push/fold, 6 left (3 paid), equal stacks, folded to the hero.
    pf = {}
    for pos, seat in (("UTG", 2), ("HJ", 3), ("CO", 4), ("BTN", 5), ("SB", 0)):
        pf[pos] = {bb: pair([bb] * 6, seat) for bb in (3, 5, 8, 10, 12)}
    out["push_6_left"] = pf
    # 2. Bubble, 4 left (3 paid): seats 0 SB, 1 BB, 2 CO, 3 BTN.
    out["bubble_push_btn"] = {bb: pair([25, 25, 25, bb], 3) for bb in (5, 8, 12)}
    out["bubble_call_medium_vs_leader"] = pair([40, 20, 10, 10], 1, actions={0: "a"})  # BB 20 vs SB 40 shove
    out["bubble_call_leader_vs_short"] = pair([5, 40, 20, 15], 1, actions={0: "a"})  # BB 40 vs SB 5 shove
    out["bubble_call_medium_vs_short"] = pair([5, 20, 40, 15], 1, actions={0: "a"})  # BB 20 vs SB 5 shove
    # 3. Short-stack survival: SB with 1.5 and 3 bb vs a 25 bb big blind, 4 left and 6 left.
    out["survival_sb_4_left"] = {bb: pair([bb, 25, 25, 25], 0) for bb in (1.5, 3)}
    out["survival_sb_6_left"] = {bb: pair([bb, 25, 25, 25, 25, 25], 0) for bb in (1.5, 3)}
    # 4. Heads-up (2 left; prizes 3.0 / 1.8): ICM is linear in chips there, so both should agree.
    hu = (3.0, 1.8, 0, 0, 0, 0)
    out["hu_push_button"] = {bb: pair([30 - bb, bb], 1, prizes=hu) for bb in (5, 10)}
    out["hu_call_bb"] = {bb: pair([bb, 30 - bb], 0, actions={1: "a"}, prizes=hu) for bb in (5, 10)}
    json.dump(out, open("results/sng/icm0_scenarios.json", "w"), indent=1)
    lines = ["# SNG-ICM0 decision charts\n",
             "Share of starting combos (%) that shove or call; `chips` = chip-EV twin, `icm` = ICM0. "
             "Prizes 3.0/1.8/1.2 buy-ins for 1st-3rd (heads-up 3.0/1.8). Built from real PokerKit states "
             "(`sng/scenarios.py`); opponents are modelled as chip-EV callers (see `poker/agents/icm0.py`).\n",
             "## Push/fold, 6 left, equal stacks, folded to the hero\n",
             "| Position | " + " | ".join(f"{bb} bb chips / ICM" for bb in (3, 5, 8, 10, 12)) + " |",
             "|---|" + "---|" * 5]
    for pos, row in pf.items():
        lines.append(f"| {pos} | " + " | ".join(f"{v['chips']} / {v['icm']}" for v in row.values()) + " |")
    lines.append("")

    def row(title, d):
        lines.append(f"- {title}: chips {d['chips']}%, ICM {d['icm']}%")

    lines.append("## Bubble (4 left, 3 paid)\n")
    for bb, d in out["bubble_push_btn"].items():
        row(f"button shove with {bb} bb, others 25 bb", d)
    row("big blind 20 bb calls a 40 bb chip leader's small-blind shove", out["bubble_call_medium_vs_leader"])
    row("big blind 40 bb (chip leader) calls a 5 bb small-blind shove", out["bubble_call_leader_vs_short"])
    row("big blind 20 bb calls a 5 bb small-blind shove", out["bubble_call_medium_vs_short"])
    lines.append("\n## Short-stack survival (small blind, big blind has 25 bb)\n")
    for k in ("survival_sb_4_left", "survival_sb_6_left"):
        for bb, d in out[k].items():
            row(f"{k.split('_')[2]} left, {bb} bb", d)
    lines.append("\n## Heads-up (ICM = chips there)\n")
    for bb, d in out["hu_push_button"].items():
        row(f"button shove with {bb} bb", d)
    for bb, d in out["hu_call_bb"].items():
        row(f"big blind with {bb} bb calls a 25 bb button shove", d)
    open("results/sng/icm0_scenarios.md", "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
