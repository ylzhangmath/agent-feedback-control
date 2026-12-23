"""Exploratory matched-role diagnostic. Conditional on a non-error read, not a deployment score."""
import numpy as np
import shared as io
import evaluate as ev


def audit():
    rows,xs=ev.combine()
    scores,intervals=[],[]
    for level in ['coarse','fine']:
        select=[i for i,r in enumerate(rows) if r['read'] and r[level] in (1,2)]
        subset=[rows[i] for i in select]
        # Both tasks use 0 for neutral and 1 for useful / witnessed preparation.
        y=np.array([int(r['coarse']==2) for r in subset])
        if level=='fine':
            assert len(y)==661 and y.sum()==511
        for split in ev.SPLITS:
            folds=np.array([r[split] for r in subset])
            pred={}
            for method,x in xs.items():
                p=np.full(len(y),-1)
                x=x[select]
                for value in sorted(set(folds)):
                    test=folds==value
                    p[test]=ev.fit(x[~test],y[~test],x[test],2)
                assert min(p)>=0
                pred[method]=p
            for group,ix in ev.slices(subset):
                if group in ('all','20+'):
                    intervals.extend(ev.boot(y[ix],{m:p[ix] for m,p in pred.items()},
                       np.array([r['task'] for r in subset])[ix],2,split,level,group))
                for method,p in pred.items():
                    cm=ev.matrix(y[ix],p[ix],2)
                    a,b=cm.sum(axis=1)
                    scores.append(dict(level=level,split=split,subset=group,method=method,
                        neutral=int(a),positive=int(b),hit_neutral=int(cm[0,0]),hit_positive=int(cm[1,1]),
                        macro=round(float(ev.metric(cm)),6) if a and b else ''))
    io.table('read_only',scores)
    io.table('read_intervals',intervals)


if __name__=='__main__':
    audit()
