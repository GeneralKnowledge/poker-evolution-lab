import sys
import json,gzip,random
from collections import defaultdict
rows=[json.loads(x) for x in gzip.open('sys.argv[1]','rt')]
fa=[r for r in rows if r['type'] in('pre_facing_allin','post_facing_allin') and r.get('eq') is not None and r.get('req') is not None and 'fold' in r['alts'] and 'call' in r['alts']]
print('facing all-in with receipt',len(fa))
cl=sorted({(r['pop'],r['t'],r['rotation']) for r in rows}); N=len(cl)
def bins(m):
    return '<0' if m<0 else '0-.05' if m<.05 else '.05-.10' if m<.10 else '.10-.20' if m<.20 else '>=.20'
by=defaultdict(list)
for r in fa: by[(r['type'][:3],bins(r['eq']-r['req']))].append(r)
out={}
for k in sorted(by):
    sub=by[k]
    per=defaultdict(float); perb=defaultdict(float)
    for r in sub:
        c=(r['pop'],r['t'],r['rotation'])
        per[c]+=(r['alts']['fold'][1]-r['alts']['call'][1])*r['weight']
        perb[c]+=(r['alts']['fold'][0]-r['alts']['call'][0])*r['weight']
    rng=random.Random(3); vals=[]
    for _ in range(400): vals.append(sum(per.get(cl[rng.randrange(N)],0) for _ in range(N))/N)
    vals.sort()
    calls=sum(1 for r in sub if r['chosen']=='call')
    m_eq=sum(r['eq'] for r in sub)/len(sub); m_true=sum(r['eq_true'] for r in sub)/len(sub); m_req=sum(r['req'] for r in sub)/len(sub)
    out[str(k)]={'n':len(sub),'called':calls,'stated':round(m_eq,3),'true':round(m_true,3),'req':round(m_req,3),
                 'fold_minus_call_icm_per_sng':round(sum(per.values())/N,4),'ci':[round(vals[10],4),round(vals[389],4)],
                 'fold_minus_call_bb_per_sng':round(sum(perb.values())/N,3)}
    print(k,out[str(k)])
json.dump(out,open('sys.argv[2]','w'),indent=1)
