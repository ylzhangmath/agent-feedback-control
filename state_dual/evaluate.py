"""Paired readouts. Labels never enter the feature dictionaries."""
from collections import Counter
import numpy as np
import shared as io

FINE = ['progress','prep','neutral','error']
COARSE = ['error','neutral','useful']
METHODS = ['base','Y','K','YK','role','current','changes','old','old_YK','role_Y','role_K',
           'current_dy','current_dk']
SPLITS = ['question','domain']


def combine():
    prior = io.PREV/'data'
    templates = {r['task']:r['template'] for r in io.read('partitions',prior)}
    canonical = {k:min(t for t,v in templates.items() if k==v) for k in set(templates.values())}
    all_obs = {r['rid']:r['observations'] for r in io.read('prefix')}
    rows, features = [], []
    for r in io.read('steps',prior):
        task = canonical[templates[r['task']]]
        for t,v in zip(r['steps'],all_obs.pop(r['rid']),strict=True):
            assert t['i']==v['i']
            old = t['now']+t['context']
            ctl = t['now'][:3]+t['now'][5:]+t['context'][-2:]
            y, k = v['y0']+v['dy'], v['k0']+v['dk']
            features.append(dict(base=ctl, Y=ctl+y, K=ctl+k, YK=ctl+y+k,
                role=ctl+[y[0],k[0]], current=ctl+v['y0']+v['k0'],
                changes=ctl+v['dy']+v['dk'], old=old,old_YK=old+y+k,
                role_Y=ctl+y+[k[0]],role_K=ctl+k+[y[0]],
                current_dy=ctl+y+v['k0'],current_dk=ctl+v['y0']+k))
            rows.append(dict(task=task, original=r['task'], rid=r['rid'], pos=t['pos'], n=r['n'],
                domain=r['group'] if r['family'] in ('tau2','bfcl') else 'research',
                question=int(io.sig(task),16)%5, coarse=t['label']+1,
                fine=FINE.index(t['fine']) if t['fine'] in FINE else -1,
                Y=int(bool(v['dy'][0] or v['dy'][1])), K=int(bool(v['dk'][0])),
                neg=int(v['dk'][4]), read=int(v['k0'][0]), size=v['digest_bytes']))
    assert not all_obs and len(rows)==3404
    return rows, {m:np.asarray([f[m] for f in features],float) for m in METHODS}


def fit(x,y,test,classes):
    mu, sd = x.mean(axis=0), np.maximum(.1,x.std(axis=0))
    x = np.column_stack([np.ones(len(x)),(x-mu)/sd])
    test = np.column_stack([np.ones(len(test)),(test-mu)/sd])
    coef = np.zeros((x.shape[1],classes))
    n = np.bincount(y,minlength=classes)
    assert min(n)>0
    w = (1/(classes*n[y]))[:,None]
    target = np.eye(classes)[y]
    step = 1/(np.linalg.eigvalsh(x.T@(x*w))[-1]*.5+.02)
    for _ in range(160):
        z = x@coef
        z = np.exp(z-z.max(axis=1,keepdims=True))
        grad = x.T@((z/z.sum(axis=1,keepdims=True)-target)*w)
        grad[1:] += .02*coef[1:]
        coef -= step*grad
    return (test@coef).argmax(axis=1)


def models(rows, xs):
    for split in SPLITS:
        for level, classes in [('coarse',3),('fine',4)]:
            labels=np.array([r[level] for r in rows])
            pred={m:np.full(len(rows),-1) for m in METHODS}
            for value in sorted({r[split] for r in rows}):
                test=np.array([r[split]==value for r in rows])
                train=(~test)&(labels>=0)
                assert {r['task'] for r,q in zip(rows,test) if q}.isdisjoint(
                    r['task'] for r,q in zip(rows,train) if q)
                for m in METHODS:
                    pred[m][test]=fit(xs[m][train],labels[train],xs[m][test],classes)
            for m in METHODS:
                assert min(pred[m])>=0
            yield split,level,pred


def matrix(y,p,n):
    return np.bincount(y*n+p,minlength=n*n).reshape((n,n))


def f1(cm):
    support = cm.sum(axis=-1)+cm.sum(axis=-2)
    return 2*cm.diagonal(axis1=-2,axis2=-1)/np.maximum(1,support)


def metric(cm):
    # The error class remains in the confusion matrix for both tasks.
    return f1(cm)[...,:3].mean(axis=-1)


def slices(rows):
    yield 'all', np.ones(len(rows),bool)
    yield '20+', np.array([r['n']>=20 for r in rows])
    for k in sorted({r['domain'] for r in rows}):
        yield k, np.array([r['domain']==k for r in rows])


def boot(y, pred, tasks, n, split, level, subset):
    # Fixed-prediction paired cluster resampling, not refitting on bootstrap replicates.
    keys=sorted(set(tasks))
    rng=np.random.default_rng(160016)
    weights=rng.multinomial(len(keys), np.full(len(keys),1/len(keys)),1000)
    values={}
    for m,p in pred.items():
        cms=np.array([matrix(y[tasks==k],p[tasks==k],n) for k in keys])
        cm=(weights@cms.reshape(len(keys),-1)).reshape(-1,n,n)
        values[m]=metric(np.concatenate([cms.sum(axis=0)[None],cm]))
    pairs=[('YK',k) for k in ['Y','K','role','current','old','role_Y','role_K','current_dy','current_dk']]+[('old_YK','old')]
    for a,b in pairs:
        diff=values[a]-values[b]
        lo,hi=np.percentile(diff[1:],[2.5,97.5])
        yield dict(level=level,split=split,subset=subset,left=a,right=b,clusters=len(keys),
                   diff=round(float(diff[0]),6),low=round(float(lo),6),high=round(float(hi),6))


def evaluate():
    rows, xs=combine()
    coarse=np.array([r['coarse'] for r in rows])
    stats, detail, cmrows, intervals = [],[],[],[]
    for split,level,pred in models(rows,xs):
        label_names=COARSE if level=='coarse' else FINE
        n=len(label_names)
        y=np.array([r[level] for r in rows])
        tasks=np.array([r['task'] for r in rows])
        for i,r in enumerate(rows):
            r.update({split+'_'+level+'_'+m:int(p[i]) for m,p in pred.items()})
        for group,ix in slices(rows):
            sub=ix&(y>=0)
            if group in ('all','20+'):
                intervals.extend(boot(y[sub],{m:p[sub] for m,p in pred.items()},tasks[sub],n,split,level,group))
            for m,p in pred.items():
                cm=matrix(y[sub],p[sub],n)
                f=f1(cm)
                # For individual-domain slices do not average structurally absent classes.
                supported=cm.sum(axis=1)>0
                tag=dict(level=level,split=split,subset=group,method=m)
                stats.append(dict(**tag, n=int(sub.sum()),unlabeled=int((ix&~sub).sum()),
                  score=round(float(metric(cm)),6) if supported[:3].all() else '',
                  macro=round(float(f.mean()),6) if supported.all() else '',
                  accuracy=io.fraction(cm.trace(),cm.sum())))
                for i,name in enumerate(label_names):
                    emit=int((ix&(p==i)).sum())
                    known=int(cm[:,i].sum())
                    actual=int(cm[i].sum())
                    correct=int(cm[i,i])
                    possible=int((ix&(p==i)&(y<0)&(coarse==[2,2,1,0][i])).sum()) if level=='fine' else 0
                    detail.append(dict(**tag,label=name,actual=actual,hit=correct,emit=emit,
                         unverified=emit-known,precision=io.fraction(correct,known),
                         recall=io.fraction(correct,actual),f1=round(float(f[i]),6) if actual else '',
                         floor=io.fraction(correct,emit),ceiling=io.fraction(correct+possible,emit)))
                    if m in ('YK','old','old_YK'):
                        cmrows.append(dict(**tag,label=name,**{k:int(cm[i,j]) for j,k in enumerate(label_names)},
                                           **({} if n==4 else {'prep':'','progress':''}),
                                           **({} if n==3 else {'useful':''})))
    io.table('predictions',rows)
    io.table('performance',stats)
    io.table('classes',detail)
    io.table('intervals',intervals)
    io.table('confusion',cmrows)
    def profiles():
        for group,ix in slices(rows):
            for yy,kk in [(0,0),(1,0),(0,1),(1,1)]:
                here=[r for r,q in zip(rows,ix) if q and r['Y']==yy and r['K']==kk]
                counts=Counter(r['fine'] for r in here)
                votes=Counter(r['coarse'] for r in here)
                yield dict(subset=group,Y=yy,K=kk,n=len(here),useful=votes[2],neutral=votes[1],error=votes[0],
                    new_negative=sum(x['neg'] for x in here),w_progress=counts[0],w_prep=counts[1],
                    w_neutral=counts[2],w_error=counts[3],unsplit=counts[-1])
    io.table('profiles',profiles())


if __name__=='__main__':
    evaluate()
