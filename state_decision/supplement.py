"""Post-hoc descriptive detail for the locked shock contrast and the game-level failure audit."""
import io
import csv
import sys
import numpy as np
from source21 import OUT,ROOT,r,replay


def summarize():
    b,d=({run[2]:run[7] for run in replay(p)} for p in 'BD')
    assert set(b)==set(d)
    for name,keys in [('all40',list(b)),('k29',[k for k in b if len(b[k][28][1])<8])]:
        y=np.array([[len(x[k][-1][1])==8 for x in (b,d)] for k in keys],int)
        drop=y[:,0]-y[:,1]
        boot=np.random.default_rng(21).choice(drop,size=(2000,len(keys))).mean(1)
        low,high=np.quantile(boot,[.025,.975])
        yield dict(scope=name,n=len(keys),normal=y[:,0].sum(),extra=y[:,1].sum(),
            lost=(drop==1).sum(),gained=(drop==-1).sum(),drop=round(drop.mean(),8),lo=low,hi=high)
    for p in 'OSX':
        for view in ['step10','left10','all']:
            z=[v for v in r.read(OUT/'subgroups.csv') if v['part']==p and v['view']==view and int(v['runs'])>=10]
            n=sum(int(v['n']) for v in z)
            bad=sum(int(v['n']) for v in z if float(v['gap'])>.1)
            print(p,view,bad,n,round(bad/n,5))


if __name__=='__main__':
    rows=list(summarize())
    buf=io.StringIO()
    w=csv.DictWriter(buf,fieldnames=list(rows[0]),lineterminator='\n')
    w.writeheader()
    w.writerows(rows)
    file=ROOT/'paired_change.csv'
    if '--check' in sys.argv:
        assert buf.getvalue()==file.read_text()
    else:
        file.write_text(buf.getvalue())
    print(buf.getvalue())
