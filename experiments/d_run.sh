#!/bin/bash
# Experiment D runner (prereg experiments/d_bounded_prereg.md). Resumable.
cd /home/user/poker-evolution-lab
PY=/home/user/pvenv/bin/python
R=/home/user/d_runs; mkdir -p $R
pgrep -f sharingan-serve >/dev/null || (cd /tmp/sharingan && nohup src/target/release/sharingan-serve --blueprint weights/B-local-2e10.plcp --buckets data/buckets-200 --sizing local --no-auth --no-search --bind 127.0.0.1:8090 --model-id B-local-2e10 --rate-rps 1000000 --rate-burst 1000000 > /tmp/sharingan_serve.log 2>&1 &)
sleep 5
[ -f results/d_strength.json ] || $PY research/d_strength.py results/d_strength.json >> $R/strength.log 2>&1
[ -f results/d_abr.json ] || $PY research/exploit_abr.py bounded:8090 --init training/checkpoints/ppo_s48.npz --iters 960 --decks 25 \
  --seed-base 165000000 --confirm --eval-seeds 459 465 --eval-decks 1000 --run $R/abr --out results/d_abr.json >> $R/abr.log 2>&1
echo DONE > $R/done
