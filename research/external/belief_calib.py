"""Calibration side check for X2 (run after the frozen held-out eval): predicted equity vs the hands that continue
against a river value bet, vs the exact equity against Slumbot's real hand when it did continue.

    python -m research.external.belief_calib
"""
import json, numpy as np
from . import belief_x1x2 as X
from .river_diag import load, slumbot_reply, exact_eq
p=json.load(open('results/external/slumbot/belief_params.json'))
for part in ('dev','holdout'):
    hands,decs=load(part); H={r['key']:r for r in hands}
    rows=[]
    for d in decs:
        if d['street']!=3 or d['to_call']!=0 or d['action'][0]!='b' or d['explain'].get('why')!='value bet': continue
        r=H[d['key']]; board=r['board'][:5]
        b=X.belief_at(d,r['board'],p['k'],p['eps'],p['rates'],p['cond'])
        q=X.percentile(board); B=int(d['action'][1:])-d['my_bet']; P=d['pot']
        c=p['rates'][f"3:face{X.size_bucket(B/P)}"]
        pc=X.sig(p['k']*(q-X.match_threshold(b,q,p['k'],c['cont'])))
        s=X.scores(board); mine=s[X.hidx(d['hole'])]
        win=np.where(s>mine,1.0,np.where(s==mine,.5,0.)); wc=b*pc
        eqc=float((wc*win).sum()/wc.sum())
        rep=slumbot_reply(d,r['action']); cont = rep in ('c','b')
        rows.append((d['me'],eqc,cont,exact_eq(d['hole'],r['bot_hole'],board) if cont else None, d['explain']['eq'], float(wc.sum())))
    for pos in (0,1,None):
        rs=[x for x in rows if pos is None or x[0]==pos]; cr=[x for x in rs if x[2]]
        print(part, {0:'BB',1:'BTN',None:'all'}[pos], 'n',len(rs),'cont',len(cr),
              'pred_cont_rate',round(np.mean([x[5] for x in rs]),3),'actual_cont_rate',round(len(cr)/len(rs),3),
              'pred_eq_cont(when cont)',round(np.mean([x[1] for x in cr]),3),'actual_eq',round(np.mean([x[3] for x in cr]),3),
              'stated',round(np.mean([x[4] for x in cr]),3))
