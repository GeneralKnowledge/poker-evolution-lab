"""W1 line features (accounting, not causal): value of hands where the slot-0 player took a given post-flop line,
per field and Level 1 pooled, L1.1 vs T1-icm on the same deals. Reads histories + research/w1_attr.py scores.

    PYTHONPATH=. python research/w1_lines.py   (paths fixed to /home/user/w1/d381; writes results/w1/lines_pooled_381.json)
"""
import gzip,json,sys,math
from collections import defaultdict
sys.path.insert(0,".")
from research.level1_fields import FIELDS
H="/home/user/w1/d381"
fields=list(FIELDS)+["t1"]
def feats(hd,i):
    acts=hd["actions"]; f=set()
    pre_raisers=[s for st,s,k,a in acts if st==0 and k=="r"]
    caller = pre_raisers and pre_raisers[-1]!=i and any(st>=1 for st,*_ in acts)
    my_bet_streets=set(); faced=defaultdict(int); calls_post=0; bet_then_raised_cont=False
    lastbet=None
    for st,s,k,a in acts:
        if st==0: continue
        if s==i:
            if k=="r":
                if lastbet is not None and lastbet[0]==st and lastbet[1]!=i: pass
                my_bet_streets.add(st)
            elif k=="c" and lastbet is not None and lastbet[0]==st and lastbet[1]!=i:
                calls_post+=1
                if st in my_bet_streets: bet_then_raised_cont=True
            elif k=="f" and lastbet and lastbet[0]==st and st in my_bet_streets: f.add("bet_then_folded_to_raise")
        if k=="r": lastbet=(st,s)
    # led into preflop raiser out of position on flop
    if caller:
        flop=[x for x in acts if x[0]==1]
        if flop and flop[0][1]==i and flop[0][2]=="r": f.add("caller_led_flop")
    if bet_then_raised_cont: f.add("bet_then_called_raise")
    if calls_post>=2: f.add("called_2plus_post_bets")
    if my_bet_streets and not any(x[0]>=1 and x[1]!=i and x[2]=="r" for x in acts): pass
    if any(st>=1 and s!=i and k=="r" for st,s,k,a in acts) and any(st>=1 and s==i for st,s,k,a in acts):
        # faced at least one postflop bet or raise and acted after it
        seen=False
        for st,s,k,a in acts:
            if st>=1 and s!=i and k=="r": seen=True
            elif seen and s==i: f.add("faced_post_bet"); break
    if any(st>=1 for st,*_ in acts) and i in [x[1] for x in acts if x[0]>=1]: f.add("saw_flop")
    return f
res={}
for fl in fields:
  for arm in ["L1.1","T1-icm"]:
    w=json.load(open(f"{H}/381_{fl}_{arm}.jsonl.gz.w1.json"))
    bt=defaultdict(lambda: defaultdict(float)); n=defaultdict(float)
    for line,row in zip(gzip.open(f"{H}/381_{fl}_{arm}.jsonl.gz","rt"),w):
        hist=json.loads(line); hs=[hd for hd in hist["hands"] if 0 in hd["entrants"]][:len(row["hands"])]
        assert len(hs)==len(row["hands"])
        for hd,hr in zip(hs,row["hands"]):
            for ft in feats(hd,hd["entrants"].index(0)):
                bt[hist["t"]][ft]+=(hr["d"]-hr["luck"])/6; n[ft]+=1/300
    res[(fl,arm)]=(bt,n)
F=["faced_post_bet","saw_flop","called_2plus_post_bets","bet_then_called_raise","caller_led_flop","bet_then_folded_to_raise"]
for ft in F:
    print("==",ft)
    for fl in fields:
        a,na=res[(fl,"L1.1")]; b,nb=res[(fl,"T1-icm")]
        xa=[a[t][ft] for t in range(50)]; xb=[b[t][ft] for t in range(50)]
        d=[y-x for x,y in zip(xa,xb)]; md=sum(d)/50; sd=math.sqrt(sum((v-md)**2 for v in d)/49/50)
        print("  %-14s L1.1 %+.3f (n%.2f)  T1 %+.3f (n%.2f)  T1-L1.1 %+.3f ±%.3f"%(fl,sum(xa)/50,na[ft],sum(xb)/50,nb[ft],md,1.96*sd))
print("== POOLED (L1 weighting)")
orig=["soft","competent","deceptive"]; lg=["weak_station","weak_passive","weak_lag","weak_fitfold","weak_beginner","weak_mixed"]
import json as _j
out={}
for ft in ["faced_post_bet","saw_flop","called_2plus_post_bets","bet_then_called_raise","caller_led_flop","bet_then_folded_to_raise"]:
    for arm in ["L1.1","T1-icm","diff"]:
        xs=[]
        for t in range(50):
            def v(fl,a): return res[(fl,a)][0][t][ft]
            def pv(a): return 0.5*sum(v(f,a) for f in orig)/3+0.5*sum(v(f,a) for f in lg)/6
            xs.append(pv("T1-icm")-pv("L1.1") if arm=="diff" else pv(arm))
        m=sum(xs)/50; sd=math.sqrt(sum((x-m)**2 for x in xs)/49/50)
        out[f"{ft}|{arm}"]=[round(m,4),round(m-1.96*sd,4),round(m+1.96*sd,4)]
        print(" ",ft,arm,out[f"{ft}|{arm}"])
_j.dump(out,open("results/w1/lines_pooled_381.json","w"),indent=1)
