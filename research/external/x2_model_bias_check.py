"""Calibration check of x2_model_assisted.py: the fitted Slumbot response model vs the bet results that really
happened, at the spots the general rule would check (flip) and the ones it keeps. Read-only.

    python -m research.external.x2_model_bias_check
"""
import json, math, numpy as np
from . import belief_x1x2 as X
from .belief_ablation import belief, design, features, p_continue
from .river_diag import load, slumbot_reply
P=json.load(open('results/external/slumbot/belief_ablation_params.json'))
for part in ('dev','holdout'):
    hands,decs=load(part); H={r['key']:r for r in hands}
    rows=[]
    for d in decs:
        if d["street"]!=3 or d["to_call"]!=0 or d["action"][0]!="b" or d["explain"].get("why")!="value bet": continue
        r=H[d["key"]]; board=r["board"][:5]
        b=belief("A3_generic",d,r["board"],P); Bt,Pt=int(d["action"][1:])-d["my_bet"],d["pot"]
        s=X.scores(board); mine=s[X.hidx(d["hole"])]; win=np.where(s>mine,1.,np.where(s==mine,.5,0.))
        wc=b*p_continue("A3_generic",b,board,3,Bt/Pt,P)
        ev_bet=(1-wc.sum())*Pt+float((wc*(win*(Pt+2*Bt)-Bt)).sum()); flip= ev_bet <= float((b*win).sum())*Pt
        ai=X.hidx(r["bot_hole"]); w=float(win[ai])
        D=design(features(board),3,Bt/Pt,False)[ai:ai+1]; pc=float(X.sig(D@np.array(P["w_cont"]))[0])
        model_bet=(1-pc)*Pt+pc*(w*(Pt+2*Bt)-Bt)
        real_bet=r["winnings"]+Pt/2
        rep=slumbot_reply(d,r["action"])
        rows.append((flip,d["me"],model_bet/100,real_bet/100,pc,rep, w))
    for f in (True,False):
        rs=[x for x in rows if x[0]==f]
        dlt=np.array([x[2]-x[3] for x in rs])
        print(part,'flip' if f else 'kept',len(rs),'model-real bet line bb/spot',round(dlt.mean(),2),'+/-',round(1.96*dlt.std(ddof=1)/math.sqrt(len(rs)),2),
              'pred cont',round(np.mean([x[4] for x in rs]),3),'actual cont',round(np.mean([x[5] in ('c','b') for x in rs]),3),
              'raise share',round(np.mean([x[5]=='b' for x in rs]),3))
