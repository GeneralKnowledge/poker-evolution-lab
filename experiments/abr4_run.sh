#!/bin/bash
cd /home/user/pel-pr3
PY=/home/user/pvenv/bin/python
R=/home/user/abr4; mkdir -p $R
pgrep -f sharingan-serve >/dev/null || (cd /tmp/sharingan && nohup src/target/release/sharingan-serve --blueprint weights/B-local-2e10.plcp --buckets data/buckets-200 --sizing local --no-auth --no-search --bind 127.0.0.1:8090 --model-id B-local-2e10 --rate-rps 1000000 --rate-burst 1000000 > /tmp/sharingan_serve.log 2>&1 &)
sleep 5
[ -f results/abr4_router.json ] || $PY research/exploit_abr.py fallback:8090,router,results/fallback_router.json \
  --init training/checkpoints/ppo_s48.npz --iters 960 --decks 25 --seed-base 185000000 --confirm \
  --eval-seeds 466 467 --eval-decks 1000 --run $R/router --out results/abr4_router.json >> $R/router.log 2>&1
echo DONE > $R/done
