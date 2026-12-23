"""Post-hoc audit of first-checkpoint weighting. No new estimator or tuning."""
import csv
import io
import sys
import numpy as np
from cohorts import ROOT,OUT,r
from events import Dataset,public,T
from assess import bins,rnd
from joint20 import probabilities


def audit(p):
    d=Dataset(p,public(p))
    ids,pools,_=probabilities(d)
    assert np.array_equal(ids,np.arange(len(d.code)))
    runs,first,counts=np.unique(d.run,return_index=True,return_counts=True)
    assert (d.meta['k'][first]==10).all()
    truth=d.truth[first,T]
    assert np.array_equal(truth[d.run],d.truth[:,T])
    estimate=pools['bias'][first,T]
    ref=next(x for x in r.read(OUT/'risk.csv') if x['part']==p and x['model']=='bias'
             and x['target']=='terminal' and x['view']=='first')
    eq=d.weight(first)
    inherited=d.weight(ids)[first]
    assert np.allclose(eq/counts,inherited)
    for name,w in [('equal_run',eq),('pooled_first',inherited/inherited.sum())]:
        _,ece=bins(truth,estimate,w)
        row=dict(part=p,weights=name,runs=len(runs),forecast=rnd(w@estimate),observed=rnd(w@truth),
                 ece=rnd(ece),points_if_success=rnd(np.average(counts[truth==1],weights=w[truth==1])),
                 points_if_failure=rnd(np.average(counts[truth==0],weights=w[truth==0])))
        if name=='equal_run':
            for key in ('forecast','observed','ece'):
                assert abs(row[key]-float(ref[key]))<1e-7
        yield row


if __name__=='__main__':
    data=[z for p in 'OSX' for z in audit(p)]
    buf=io.StringIO()
    out=csv.DictWriter(buf,fieldnames=list(data[0]),lineterminator='\n')
    out.writeheader()
    out.writerows(data)
    path=ROOT/'first_point.csv'
    if '--check' in sys.argv:
        assert path.read_text()==buf.getvalue()
    else:
        path.write_text(buf.getvalue())
    print(buf.getvalue())
