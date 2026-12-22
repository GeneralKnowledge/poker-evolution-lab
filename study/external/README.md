# External poker projects study (2026-12-22)

Diagnostic tools and results from the study of GTOpen, the Pluribus opponent-exploitation thesis code, OpenSpiel and
PokerRL. Write-up: https://claude.ai/artifact/7b2JehBvsQoVEv3uF3CLzf

This folder is measurement infrastructure. It is not part of any strategy, it never changes L1.1, and this branch is
not meant to merge into the strategy path. No seeds were used: spots come from existing records (P7 O2, seed 9942).
Dev seeds 400-419 are set aside for this study.

External code is run beside the lab, never copied in. GTOpen and OpenSpiel are Apache 2.0. The Pluribus repo declares
GPLv3 (setup.py) with no LICENSE file, so nothing from it is used here.

## Setup

The scripts import lab code from three checkouts, passed by environment variable:

```bash
git worktree add ../pel-p7  origin/claude/project-thread-kq55mz   # selfplay/ (P7), poker/  -> PEL_P7
git worktree add ../pel-cfr origin/claude/cfr-hu-pushfold         # poker/cfr/pushfold.py   -> PEL_CFR
git worktree add ../pel-p3  origin/claude/p3-cfr-small-games      # poker/cfr (Kuhn/Leduc)  -> PEL_P3
pip install -r requirements.txt                                    # open_spiel 2.0.2, pokerkit, phevaluator
```

GTOpen 1.64.1 (commit c71a56142), CPU build:

```bash
git clone https://github.com/MatthewPDingle/GTOpen && cd GTOpen && git checkout c71a56142
rustup toolchain install 1.98 --profile minimal && rustup override set 1.98
cargo build --release -p solver -p server
./target/release/gto-server          # http://127.0.0.1:3737, run from the GTOpen root
```

## Commands (run from the repository root)

| Result file | Command | Time (4-core cloud CPU) |
| --- | --- | --- |
| `spots_all.json` (not kept, ~7,200 spots) | `PEL_P7=../pel-p7 OUT=spots_all.json python3 study/external/pick_spots.py` | ~3 min |
| `results/spots_pick.json` | hand-picked 15 from `spots_all.json` (selection rule in the write-up) | - |
| `results/gto_results.json` | `python3 study/external/gto_spot.py study/external/results/spots_pick.json study/external/results/gto_results.json` | ~12 min |
| `results/gto_chip_results.json` | `python3 study/external/gto_chip.py study/external/results/spots_pick.json study/external/results/gto_chip_results.json` | ~6 min |
| `results/pf_cross.json` | `PEL_CFR=../pel-cfr python3 study/external/pf_cross.py` | ~1 min |
| `results/abr_leduc.json` | `PEL_P3=../pel-p3 python3 study/external/abr_leduc.py` | ~25 min |
| `results/abr_leduc_warm.json` | `PEL_P3=../pel-p3 python3 study/external/abr_leduc.py --warm` | ~25 min |
| `results/nashconv3p.json` | `python3 study/external/nashconv3p.py` (3-player Kuhn finishes in 30 s; 3-player Leduc is very slow in Python CFR+) | - |
| `results/leduc_frontier.json` | `PEL_P3=../pel-p3 python3 study/external/leduc_frontier.py` | see file |

`pick_spots.py` reads `/mnt/project-files/poker-p7/o2-9942/<population>/reference/records.jsonl.gz`.

## Labels

GTOpen verdicts are kept in two separate labelled sets and never overwrite each other:

- `equilibrium`: GTOpen solve with every seat free (what game theory says at this spot).
- `opponent_locked`: the same spot with the shover's range locked to the actual opponent's range (whether that
  opponent changes the answer). Not run yet.

The 15 spots were picked from the costliest decisions on purpose. They are diagnostic cases, not a sample: they say
nothing about L1.1's overall error rate.
