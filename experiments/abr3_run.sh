#!/bin/bash
# ABR3 runner (prereg experiments/abr3_stronger_attacker_prereg.md). Resumable: exploit_abr.py resumes from state.pt.
set -u
cd /home/user/poker-evolution-lab
PY=/home/user/pvenv/bin/python
R=/home/user/abr3
mkdir -p $R
pgrep -f sharingan-serve >/dev/null || (cd /tmp/sharingan && nohup src/target/release/sharingan-serve --blueprint weights/B-local-2e10.plcp --buckets data/buckets-200 --sizing local --no-auth --no-search --bind 127.0.0.1:8090 --model-id B-local-2e10 --rate-rps 1000000 --rate-burst 1000000 > /tmp/sharingan_serve.log 2>&1 &)
sleep 5
INIT=training/checkpoints/ppo_s48.npz
ROUTER=fallback:8090,router,results/fallback_router.json
if [ ! -f results/abr3_untrained_router.json ]; then
  $PY -c "
import json, sys; sys.path.insert(0, '.')
from research.exploit_abr import evaluate
ev = evaluate('$ROUTER', '$INIT', [455, 456], 1000, allow_confirm=True)
json.dump({'status': 'untrained s48 in the exploiter seat vs 5 routers (iteration 0), confirm seeds', 'eval': ev},
          open('results/abr3_untrained_router.json', 'w'), indent=1)" >> $R/untrained.log 2>&1
fi
[ -f results/abr3_s48.json ] || $PY research/exploit_abr.py neural:$INIT --init $INIT --iters 3000 --seed-base 145000000 \
  --confirm --eval-seeds 455 456 --eval-decks 1000 --run $R/s48 --out results/abr3_s48.json >> $R/s48.log 2>&1
[ -f results/abr3_router.json ] || $PY research/exploit_abr.py $ROUTER --init $INIT --iters 3000 --seed-base 125000000 \
  --confirm --eval-seeds 455 456 --eval-decks 1000 --run $R/router --out results/abr3_router.json >> $R/router.log 2>&1
echo DONE > $R/done
