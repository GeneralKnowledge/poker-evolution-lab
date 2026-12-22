import json,gzip,random,sys
from collections import defaultdict
sys.path.insert(0,'.')
from research.p0_loss_map import NORM,_norm_vals
rows=[json.loads(x) for x in gzip.open('sys.argv[1]','rt')]
cl=defaultdict(list)
for r in rows: cl[(r['pop'],r['t'],r['rotation'])].append(r)
keys=sorted(cl); N=len(keys)
def grp(r): return (r['type'],NORM.get(r['chosen'],r['chosen']))
def adv(rs,g,alt,idx):
    s=0
    for r in rs:
        if grp(r)!=g: continue
        v=_norm_vals(r)
        if alt in v and NORM.get(r['chosen'],r['chosen'])!=alt: s+=(v[alt][idx]-v['chosen'][idx])*r['weight']
    return s
def boot(g,alt,idx,reps=400):
    per={k:adv(cl[k],g,alt,idx) for k in keys}
    rng=random.Random(5); vals=[]
    for _ in range(reps):
        vals.append(sum(per[keys[rng.randrange(N)]] for _ in range(N))/N)
    vals.sort(); return round(sum(per.values())/N,4),[round(vals[10],4),round(vals[389],4)]
tests=[(('pre_first_in','fold'),'raise_small'),(('post_check_option','raise_big'),'allin'),(('post_facing_bet','call'),'fold'),
       (('post_check_option','call'),'raise_small'),(('pre_limped','call'),'raise_small'),(('pre_facing_allin','call'),'fold'),
       (('pre_facing_allin','fold'),'call'),(('post_facing_allin','call'),'fold'),(('post_facing_allin','fold'),'call'),
       (('pre_facing_raise','call'),'fold'),(('pre_first_in','raise_small'),'fold'),(('pre_first_in','raise_small'),'allin')]
out={}
for g,alt in tests:
    icm_=boot(g,alt,1); bb=boot(g,alt,0)
    n=sum(1 for r in rows if grp(r)==g)
    # per pop in-sample
    pp={}
    for p in sorted({r['pop'] for r in rows}):
        ks=[k for k in keys if k[0]==p]
        pp[p]=round(sum(adv(cl[k],g,alt,1) for k in ks)/len(ks),4)
    out[f"{g[0]}|{g[1]}->{alt}"]={"n":n,"icm":icm_,"bb":bb,"icm_by_pop":pp}
    print(g,alt,n,'ICM',icm_,'bb',bb); print('   ',pp)
json.dump(out,open('sys.argv[2]','w'),indent=1)
