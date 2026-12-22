"""AX3 ablation: which grammar features carry the post-flop next-action gain (each alone on top of SH, and each
dropped from SHG). Dev only; same split and model as research/alien/language.py.

    python -m research.alien.language_ablation   (uses the /tmp/alien_o2_9942.npz cache from language.py)
"""
import warnings

import numpy as np
from research.alien.data import load, split_of, TOKENS
from research.alien import language as L
from sklearn.feature_extraction import DictVectorizer
from sklearn.linear_model import LogisticRegression

warnings.filterwarnings('ignore')
cols=load('/mnt/project-files/poker-p7/o2-9942','/tmp/alien_o2_9942.npz')
rows,idx=L.features(cols)
post=cols['street'][idx]>0
rows=[r for r,p in zip(rows,post) if p]; idx=idx[post]
fit=np.array([split_of(t)=='fit' for t in cols['t'][idx]])
y=np.array([L.KIND[TOKENS[i]] for i in cols['token'][idx]])
def score(keep):
    ds=[]
    for sit,hud,gram in rows:
        d={f"s.{k}={v}":1 for k,v in sit.items()}; d.update({f"h.{k}={v}":1 for k,v in hud.items()})
        d.update({f"g.{k}={v}":1 for k,v in gram.items() if k in keep}); ds.append(d)
    X=DictVectorizer().fit_transform(ds)
    m=LogisticRegression(C=0.5,max_iter=300).fit(X[fit],y[fit]); p=m.predict_proba(X[~fit]); c=list(m.classes_)
    return float(-np.log(np.clip(p[np.arange((~fit).sum()),[c.index(v) for v in y[~fit]]],1e-9,1)).mean())
base=score(set())
allg=['own_now','own_prev','line','la','las','nagg','prevhand','xr','line_st','la_las']
full=score(set(allg))
print('postflop SH',round(base,4),'SHG',round(full,4),'gain',round(base-full,4))
for g in ['own_now','own_prev','line','la','las','nagg','prevhand',('la','las','la_las'),('own_now','xr'),('line','line_st')]:
    k=set(g) if isinstance(g,tuple) else {g}
    print('only',g,round(base-score(k),4),'| drop',g,round(score(set(allg)-k)-full,4),flush=True)
