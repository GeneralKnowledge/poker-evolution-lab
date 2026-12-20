#!/bin/bash
# R1 runner (pre-registered in experiments/r1_robustness_prereg.md). Every step is resumable:
# re-running the script skips finished steps and resumes the interrupted one.
#   experiments/r1_run.sh A|B|C|eval-s48|eval-A|eval-B|eval-C|heldout-A|heldout-B|heldout-C
set -e
cd "$(dirname "$0")/.."
PY=${PY:-/home/user/pvenv/bin/python}
R=${R1_DIR:-/home/user/r1}
S48=training/checkpoints/ppo_s48.npz
ROUTER=fallback:8090,router,results/fallback_router.json  # needs the local SHARINGAN server
ITERS=2000
ppo() {  # arm seed_base until [league]
  $PY -m training.ppo --init $S48 --run $R/$1 --device cpu --workers 4 --decks 8 --minutes 100000 \
    --eval-every 10 --eval-decks 0 --seed-base $2 --until-iter $3 ${4:+--league $4} ${5:+--history-init $5} \
    >> $R/$1.log 2>&1
}
fin() { echo "$R/$1/it$(printf %05d $ITERS).npz"; }
mkdir -p $R
case $1 in
  A) ppo A 30000000 $ITERS ;;
  B) ppo B 40000000 $ITERS training/checkpoints/r1_league_B $S48 ;;
  C) mkdir -p $R/C_league
     for k in 0 1 2 3 4 5 6 7; do
       tgt=$S48; [ $k -gt 0 ] && tgt=$R/C/it$(printf %05d $((250 * k))).npz
       if [ ! -f $R/C_league/ex$k.npz ]; then
         mkdir -p $R/C_ex$k
         $PY -c "import sys; sys.path.insert(0, '.'); from research.exploit_abr import train; train('neural:$tgt', 500, 4, 8, '$R/C_ex$k', seed_base=$((60000000 + k * 1000000)))" >> $R/C_ex$k.log 2>&1
         cp $R/C_ex$k/exploiter.npz $R/C_league/ex$k.npz
       fi
       ppo C 50000000 $((250 * (k + 1))) $R/C_league $S48
     done ;;
  eval-*) a=${1#eval-}; base=$((80000000 + $(echo s48 A B C router | tr ' ' '\n' | grep -nx $a | cut -d: -f1) * 5000000))
     case $a in s48) tgt=neural:$S48 ;; router) tgt=$ROUTER ;; *) tgt=neural:$(fin $a) ;; esac
     mkdir -p $R/abr_$a
     $PY research/exploit_abr.py $tgt --iters 3000 --seed-base $base --confirm --eval-seeds 485 486 \
       --eval-decks 1000 --run $R/abr_$a --out results/r1_abr_$a.json >> $R/abr_$a.log 2>&1 ;;
  heldout-*) a=${1#heldout-}
     for s in 510 511 512; do
       [ -f results/r1_heldout_${a}_$s.json ] || $PY research/r1_heldout.py neural:$(fin $a) neural:$S48 $s results/r1_heldout_${a}_$s.json >> $R/heldout_$a.log 2>&1
       [ -f results/r1_heldout_${a}_router_$s.json ] || $PY research/r1_heldout.py neural:$(fin $a) $ROUTER $s results/r1_heldout_${a}_router_$s.json >> $R/heldout_$a.log 2>&1
       [ -f results/r1_heldout_${a}_e1a_$s.json ] || $PY research/r1_heldout.py neural:$(fin $a) mathematical $s results/r1_heldout_${a}_e1a_$s.json >> $R/heldout_$a.log 2>&1
     done ;;
esac
echo "$1 done" >> $R/done.txt
