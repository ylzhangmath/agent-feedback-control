"""Descriptive sensitivity. Keep one complete encoding per environment and executor cohort."""
from transfer import *


def calculate(out):
    tables=defaultdict(list)
    data=dict(pool('SX',tables))
    sig={(v['part'],v['rid']):v['fingerprint'] for v in tables['manifest']}
    for p,d in data.items():
        kept=set()
        for i in sorted(range(len(d.sizes)),key=lambda j:sha(d.meta['rid'][j])):
            k=d.meta['role'][i],sig[p,d.meta['rid'][i]]
            if k in kept:
                d.meta['role'][i]=-1
            kept.add(k)
    rows=[]
    for p,d in data.items():
        for j in range(4):
            q,_=predict(data,p,j,tables)
            for role in [1,2]:
                ix=d.rows(d.meta['role']==role,j)
                y=d.y[ix,j]>0
                def risk(mode,layer):
                    z=q[mode,layer][0,ix]
                    return avg((z-y)**2)
                h=risk('retrain','history')
                rows.append(packed(part=p,role=role,target=TARGETS[j],n=len(ix),
                            unique=(d.meta['role']==role).sum(),retrain=h,
                            gain=risk('retrain','simple')-h,penalty=risk('zero','history')-h))
    r.OUT=out
    r.table('path_sensitivity',rows)


if __name__=='__main__':
    calculate(ROOT)
