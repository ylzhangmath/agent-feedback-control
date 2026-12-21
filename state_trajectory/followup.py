"""Exploratory compression and alternative snapshot/weighting checks."""
from summarize import *
from extract import FILES,stream
def changes(group,d):
    v=[]
    for name in (FILES if group=='public' else [group]):
        for row in stream(name):
            z=row['events']
            for t in range(10,len(z),10):
                i=len(v)
                assert row['rid']==d['rid'][i] and t==d['step'][i]
                v.append(np.sign(z[t-1][4]-z[t-2][4]))
    assert len(v)==len(d['y'])
    return np.asarray(v)[:,None]
def customcv(d,parts,models,scheme='run'):
    used=set(a for m in models.values() for a in m)
    X=np.ascontiguousarray(np.column_stack([v for c,v in parts.items() if c in used]),dtype='f')
    idx=np.array([c for c,v in parts.items() if c in used for _ in range(v.shape[1])])
    cols=[np.r_[0,1+np.flatnonzero(np.isin(idx,v))] for v in models.values()]
    folds=split(d,'task')
    y=d['y']
    pred={k:np.zeros(len(y)) for k in models}
    for f in range(4):
        a=np.flatnonzero(folds!=f);b=np.flatnonzero(folds==f)
        w=weights(d,a)
        if scheme=='window':w=np.ones(len(a))/len(a)
        if scheme=='within':
            t=d['_task'][a];k=d['_kind'][a]
            w=1/np.bincount(t)[t]
            w/=np.bincount(k,w)[k];w/=w.sum()
        p,grad=fit_many(X,y,w,a,b,list(models),cols)
        print(scheme,f,round(grad,7),flush=True)
        for key,v in zip(models,p.T):pred[key][b]=v
    return pred
def compare(d,pred,comparisons,scheme='run',subsets=None):
    y=d['y']
    names=list(pred)
    loss=np.column_stack([(v-y)**2 for v in pred.values()])
    table=[]
    for sec,sub in (subsets if subsets is not None else strata(d,True)):
        ix=np.flatnonzero(sub)
        if len(ix)==0:continue
        a,fam,ids=task_table(d,ix,loss)
        n=np.bincount(d['_task'][ix])[ids]
        if scheme!='run':
            for j,id_ in enumerate(ids):
                a[j]=loss[ix[d['_task'][ix]==id_]].mean(axis=0)
        w=1/np.bincount(fam)[fam];w/=w.sum()
        b=boot(fam)
        if scheme=='window':
            w=n/n.sum()
            b*=n*np.bincount(fam)[fam]
            b/=b.sum(axis=1,keepdims=True)
        avg=w@a
        pre=[names.index(x) for x,k in comparisons]
        post=[names.index(k) for x,k in comparisons]
        ci=np.quantile(b@(a[:,pre]-a[:,post]),[.025,.975],axis=0)
        for i,(left,right) in enumerate(comparisons):
            j,k=pre[i],post[i]
            table.append(dict(weight=scheme,section=sec,tasks=len(ids),windows=len(ix),positives=int(y[ix].sum()),
                              left=left,right=right,brier_left=avg[j],brier_right=avg[k],
                              delta=avg[j]-avg[k],lo=ci[0,i],hi=ci[1,i]))
    return table
def run(group):
    d=load(group)
    parts={'s':np.column_stack([d['B'],d['C'],d['V'],onehot(d['_kind']),onehot(d['_agent'])]),
           'l':np.column_stack([d[k] for k in GR]),'latest':changes(group,d),'smooth':d['M'][:,0:1]}
    for j,key in enumerate(['rise','fall','net','age','any','localnet','localdown'][:d['G'].shape[1]]):
        parts[key]=d['G'][:,j:j+1]
    models={k:['s',k] for k in list(parts)[2:]}
    tests=[('S',k) for k in models]+[(k,FULL) for k in models]+[('SG',FULL)]
    if group=='public':
        parts['words']=np.load(DATA/'sketch.npz')['sketch']
        for key,blocks in [('text',['s','words']),('text_last',['s','words','latest'])]:
            models[key]=blocks
            models[key+'_L']=blocks+['l']
            tests.append((key,key+'_L'))
    pred=customcv(d,parts,models)
    np.savez_compressed(OUT/(group+'_additional.npz'),**pred)
    main=dict(np.load(OUT/(group+'_task_y.npz')))
    pred.update({k:main[k] for k in ['S','SG',FULL]})
    table=compare(d,pred,tests)
    for scheme in ['within','window']:
        q=customcv(d,parts,{'S':['s'],FULL:['s','l']},scheme)
        table+=compare(d,q,[('S',FULL)],scheme,subsets=[('all',np.ones(len(d['y']),bool))])
    write(OUT/(group+'_additional.csv'),table)
    for r in table:
        if r['section']=='all':print(r['weight'],r['left'],r['right'],*[round(r[k],5) for k in ['delta','lo','hi']])
if __name__=='__main__':
    for g in sys.argv[1:]:run(g)

