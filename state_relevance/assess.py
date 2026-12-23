"""Evaluation against the three direct expert opinions. U is never a correct label."""
from collections import Counter
import numpy as np
import common as c

LABELS='XNP'
METHODS=['K','topic','history','full','no_closure','always_open']
RATE=[25,50,75,100]


def combine():
    old,x=c.dual.combine()
    feats={(r['rid'],s['pos']):s for r in c.read('links') for s in r['steps']}
    rows,features=[],[]
    for i,r in enumerate(old):
        if not r['read']:
            continue
        s=feats.pop((r['rid'],r['pos']))
        k=x['K'][i].tolist()
        t=k+s['topic']
        h=t+s['history']
        v=s['state']
        features.append(dict(K=k,topic=t,history=h,full=h+v,no_closure=h+v[4:8],
                             always_open=h+s['always_open']))
        rows.append(dict(rid=r['rid'],pos=r['pos'],domain=r['domain'],n=r['n'],task=r['task'],
           question=r['question'],expert=LABELS[r['coarse']],fresh=r['K'],gate=s['gate'],
           reason=s['reason'],search=s['search'],closed=int(v[1]),pending=int(v[0]),
           gate_open=s['gate_open'],witness=int(r['fine']==1),effect_seen=int(v[2])))
    assert not feats
    return rows,{m:np.array([f[m] for f in features]) for m in METHODS}


def scores(x,y,test):
    # Same readout as round 16, recovering ranking scores as well as class labels.
    mu,sd=x.mean(0),np.maximum(.1,x.std(0))
    x=np.column_stack([np.ones(len(x)),(x-mu)/sd])
    test=np.column_stack([np.ones(len(test)),(test-mu)/sd])
    n=np.bincount(y,minlength=3)
    assert min(n)>0
    w=(1/(3*n[y]))[:,None]
    coef=np.zeros((x.shape[1],3))
    target=np.eye(3)[y]
    step=1/(np.linalg.eigvalsh(x.T@(x*w))[-1]*.5+.02)
    for _ in range(160):
        z=x@coef
        z=np.exp(z-z.max(1,keepdims=True))
        grad=x.T@((z/z.sum(1,keepdims=True)-target)*w)
        grad[1:]+=.02*coef[1:]
        coef-=step*grad
    z=test@coef
    z=np.exp(z-z.max(1,keepdims=True))
    return z/z.sum(1,keepdims=True)


def predict(rows,features):
    y=np.array([LABELS.index(r['expert']) for r in rows])
    for split in ['question','domain']:
        for m,x in features.items():
            p=np.zeros((len(y),3))
            for level in sorted({r[split] for r in rows}):
                test=np.array([r[split]==level for r in rows])
                assert not ({r['task'] for r,q in zip(rows,test) if q} &
                            {r['task'] for r,q in zip(rows,test) if not q})
                p[test]=scores(x[~test],y[~test],x[test])
                if m=='K':
                    assert np.array_equal(p[test].argmax(1),c.dual.fit(x[~test],y[~test],x[test],3))
            assert np.allclose(p.sum(1),1)
            for r,z in zip(rows,p):
                r[split+'_'+m]=LABELS[z.argmax()]
                r[split+'_'+m+'_rank']=round(float(z.max()),9)


def cmatrix(y,p):
    a=np.zeros((3,4),int)
    np.add.at(a,([LABELS.index(q) for q in y],[(LABELS+'U').index(q) for q in p]),1)
    return a


def stats(mat):
    n=int(mat.sum())
    known=int(mat[:,:3].sum())
    wrong=known-int(mat.trace())
    num=mat.sum(0)
    a=dict(n=n,decided=known,coverage=c.frac(known,n),errors=wrong,risk=c.frac(wrong,known),
        wrong_per_100=c.frac(wrong*100,n),unknown=n-known,U_P=int(mat[2,3]),
        U_N=int(mat[1,3]),U_X=int(mat[0,3]),
        semantic_n=int(num[1]+num[2]),semantic_risk=c.frac(num[1]+num[2]-mat[1,1]-mat[2,2],num[1]+num[2]),
        macro=round(float(c.dual.metric(mat[:,:3])),6) if n==known and min(mat.sum(1)) else '')
    for i,k in enumerate(LABELS):
        a.update({k+'_n':int(num[i]),k+'_precision':c.frac(mat[i,i],num[i]),
                  k+'_recall':c.frac(mat[i,i],mat[i].sum())})
    a.update(P_as_N=int(mat[2,1]),N_as_P=int(mat[1,2]),X_as_P=int(mat[0,2]),
             screen=int(min(num[1:3])>=30 and min(a['P_precision'],a['N_precision'])>=.9))
    return a


def weights(rs):
    keys,idx=np.unique([r['task'] for r in rs],return_inverse=True)
    m=len(keys)
    w=np.random.default_rng(170017).multinomial(m,np.full(m,1/m),1000)
    return np.vstack((np.ones(m,int),w)),idx


def dist(y,p,w,idx):
    cms=np.zeros((w.shape[1],3,4),int)
    np.add.at(cms,(idx,[LABELS.index(v) for v in y],[(LABELS+'U').index(v) for v in p]),1)
    mat=(w@cms.reshape(len(cms),-1)).reshape(-1,3,4)
    def ratio(a,b):
        return np.divide(a,b,out=np.full(len(b),np.nan),where=b>0)
    issued=mat[:,:,:3].sum((1,2))
    wrong=issued-mat.trace(axis1=1,axis2=2)
    out=dict(risk=ratio(wrong,issued),coverage=issued/mat.sum((1,2)),
             P_precision=ratio(mat[:,2,2],mat[:,:,2].sum(1)),
             N_precision=ratio(mat[:,1,1],mat[:,:,1].sum(1)))
    if not mat[0,:,3].sum():
        out['macro']=c.dual.metric(mat[:,:,:3])
    return out


def interval(tag,name,vec):
    valid=vec[1:][np.isfinite(vec[1:])]
    def fmt(x):
        return round(float(x),6) if np.isfinite(x) else ''
    lo,hi=np.percentile(valid,[2.5,97.5]) if len(valid) else [np.nan]*2
    return dict(**tag,metric=name,value=fmt(vec[0]),lo=fmt(lo),hi=fmt(hi),replicates=len(valid))


def rank(rs,col,size):
    order=sorted(range(len(rs)),key=lambda j:(-rs[j][col+'_rank'],c.key((rs[j]['rid'],rs[j]['pos']))))
    p=['U']*len(rs)
    for j in order[:size]:
        p[j]=rs[j][col]
    return p


def slices(rows):
    yield 'all',rows
    yield '20+',[r for r in rows if r['n']>=20]
    yield 'fresh',[r for r in rows if r['fresh']]
    yield 'other',[r for r in rows if not r['fresh']]
    yield from c.groups(rows,'domain')


def evaluate():
    rows,features=combine()
    predict(rows,features)
    c.table('predictions',rows)
    summaries,errors,ci=[],[],[]
    for group,rs in slices(rows):
        y=[r['expert'] for r in rs]
        gate=[r['gate'] for r in rs]
        chosen=len(rs)-gate.count('U')
        w,idx=weights(rs)
        for split in ['question','domain']:
            estimates={}
            for m in METHODS+['gate']:
                if m=='gate' and split=='question':
                    continue
                for rate in (['gate'] if m=='gate' else RATE+['matched']):
                    k=chosen if rate in ('gate','matched') else round(len(rs)*rate/100)
                    p=gate if m=='gate' else rank(rs,split+'_'+m,k)
                    mat=cmatrix(y,p)
                    assert mat[:,:3].sum()==k
                    tag=dict(subset=group,split=split if m!='gate' else 'fixed',method=m,rate=rate)
                    summaries.append(dict(**tag,**stats(mat)))
                    if rate in (100,'gate','matched'):
                        for label,counts in zip(LABELS,mat):
                            errors.append(dict(**tag,expert=label,**dict(zip(LABELS+'U',map(int,counts)))))
                    if group not in ('all','20+','fresh'):
                        continue
                    d=dist(y,p,w,idx)
                    estimates[m,rate]=d
                    for name,v in d.items():
                        ci.append(interval(dict(**tag,against='',clusters=w.shape[1]),name,v))
            if estimates:
                for rate in RATE+['matched']:
                    for m in ['K','topic','history','no_closure','always_open']:
                        for metric in (['risk','macro'] if rate==100 else ['risk']):
                            ci.append(interval(dict(subset=group,split=split,method='full',rate=rate,
                              against=m,clusters=w.shape[1]),metric,
                              estimates['full',rate][metric]-estimates[m,rate][metric]))
                if split=='domain':
                    for m in ['K','full']:
                        ci.append(interval(dict(subset=group,split=split,method='gate',rate='matched',
                          against=m,clusters=w.shape[1]),'risk',estimates['gate','gate']['risk']-
                          estimates[m,'matched']['risk']))
    c.table('selective',summaries)
    c.table('confusion',errors)
    c.table('intervals',ci)
    reasons=[]
    for group,rs in slices(rows):
        for reason,sub in c.groups(rs,'reason'):
            votes=Counter(r['expert'] for r in sub)
            reasons.append(dict(subset=group,reason=reason,gate=sub[0]['gate'],n=len(sub),
                       **{k:votes[k] for k in LABELS}))
    c.table('reasons',reasons)
    return rows


if __name__=='__main__':
    evaluate()
