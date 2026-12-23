"""Rebuild all R21 results with no model inference or network access."""
from collections import defaultdict
from pathlib import Path
from time import monotonic
import numpy as np
from source21 import OUT,r
from cuts import Cuts
from predict import forecast,BASE
from metrics import compare,shock,rnd
from gate import audit_fold,select


def evaluate(d,mode,tables,archive):
    book=defaultdict(lambda:(np.full(len(d.code),np.nan),np.full(len(d.code),-1,int)))
    for j,audit,test,check,pools,fallback,seen,fold in forecast(d,mode,tables):
        audit_fold(d,mode,j,audit,test,check,pools,fallback,seen,book,tables)
    ids=np.flatnonzero(fold>=0 if d.public else (d.meta['split']==3)&~d.meta['branch'])
    compare(d,mode,ids,pools,tables)
    passed=select(d,mode,pools,ids,seen,fallback,book,tables)
    if d.p=='B':
        shock(d,pools,passed,tables)
    if not d.public:
        for i in np.flatnonzero(fold>=0):
            row=dict(rid=d.meta['rid'][i],k=int(d.meta['k'][i]),left=int(d.left[i]),truth=int(d.code[i]),
                     phase_ok=bool(passed[i]),floor=int(d.meta['floor'][i]),one=int(d.meta['one'][i]))
            row['pred']={k:[rnd(v) for v in q[i]] for k,q in pools.items() if np.isfinite(q[i,0])}
            archive.append(row)
    for group in (['all','step10','left10','first','change']):
        ix=ids if group=='all' else ids[d.labels[group][ids]]
        if not len(ix):
            continue
        name='phase' if group=='all' else group
        # Sufficient statistics to audit the public terminal Brier and ECE by game.
        for cl in np.unique(d.cluster[ix]):
            take=ix[d.cluster[ix]==cl]
            for key in dict.fromkeys([*BASE,name]):
                q=pools[key][take,-1]
                y=d.truth[take,-1]
                tables['groups'].append(dict(part=d.p,mode=mode,view=group,group=d.meta['task'][take[0]],
                     model=key,n=len(y),sum_y=int(y.sum()),sum_q=rnd(q.sum()),err2=rnd(((q-y)**2).sum()),
                     residuals=' '.join('%.10f'%x for x in np.bincount(np.minimum(4,(q*5).astype(int)),q-y,minlength=5))))


def run(dest=OUT,parts='ABCOSX'):
    r.OUT=Path(dest)
    tables=defaultdict(list)
    archive=[]
    for p in parts:
        t=monotonic()
        d=Cuts(p)
        print(p,len(d.code),'cuts',round(monotonic()-t,2),flush=True)
        for mode in d.plans:
            evaluate(d,mode,tables,archive)
            print(p,mode,round(monotonic()-t,2),flush=True)
        del d
    for key,rows in tables.items():
        r.table(key,rows)
    if archive:
        r.save(r.OUT/'local.jsonl.gz',archive)


if __name__=='__main__':
    run()
