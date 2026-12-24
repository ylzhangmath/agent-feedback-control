"""Fixed readouts. Split and training code has no access to evaluation outcomes."""
from records import *
from scores import score

MODES=['domain','zero','few','retrain']


def learn(x,y,w):
    x=np.asarray(x,float)
    w=w/w.sum()
    mu=w@x
    scale=np.maximum(.05,np.sqrt(w@((x-mu)**2)))
    a=np.column_stack([np.ones(len(x)),np.clip((x-mu)/scale,-6,6)])
    beta,_=prev.risk.logistic(a,y.astype(float),w,.005)
    return mu,scale,beta


def split(data,p,mode,fold):
    d=data[p]
    roles=d.meta['role']
    target=roles>0
    allowed=roles==0
    if fold>=0:
        target &= d.fold==fold
        allowed &= d.fold!=fold
        assert not set(d.meta['family'][allowed])&set(d.meta['family'][target])
    samples=[]
    if mode in ('few','zero'):
        for key,z in data.items():
            if key!=p:
                samples.append((key,z.meta['role']==0))
    if mode!='zero':
        if mode=='few':
            units={}
            for i in sorted(np.flatnonzero(allowed),key=lambda i:sha(d.meta['rid'][i])):
                units.setdefault(d.meta['unit'][i],i)
            ids=[units[k] for k in sorted(units,key=sha)[:8]]
            assert len(ids)==8
            allowed=np.isin(np.arange(len(roles)),ids)
        samples.append((p,allowed))
    assert all(not np.any(data[u].meta['role'][mask]) for u,mask in samples)
    return target,samples


def train(data,p,mode,j,fold,tables):
    test,trainset=split(data,p,mode,fold)
    x=[];y=[];group=[];local=[]
    for u,mask in trainset:
        z=data[u]
        ix=z.rows(mask,j)
        x.append(z.x[ix])
        y.append(z.y[ix,j]>0)
        group.append(np.char.add(u+'/',z.meta['unit'][z.run[ix]]))
        local.append(np.full(len(ix),u==p))
    x,y,group,local=map(np.concatenate,(x,y,group,local))
    w=np.ones(len(y))
    if mode=='few' and local.any() and not local.all():
        w[local]=(~local).sum()/local.sum()
    valid=support(y,group) and (mode!='few' or local.any())
    row=dict(part=p,mode=mode,target=TARGETS[j],fold=fold,units=len(set(group)),
             positive=len(set(group[y])),negative=len(set(group[~y])),points=len(x),
             local_units=len(set(group[local])),local_points=local.sum(),supported=int(valid))
    d=data[p]
    row['test_families']='|'.join(sorted(set(d.meta['family'][test])))
    layers=list(WIDTH) if mode=='retrain' else ['simple','history']
    models={}
    for layer in layers:
        a=x[:,:WIDTH[layer]]
        if valid:
            model=learn(a,y,w)
            threshold=np.quantile(score(model,a),.9) if j>=2 else np.nan
            models[layer]=(model,threshold)
        else:
            threshold=np.nan
        tables['fits'].append(packed(**row,layer=layer,threshold=threshold))
    return d.rows(test,j),models,layers


def predict(data,p,j,tables):
    d=data[p]
    results={}
    refits={}
    for mode in MODES:
        seen=np.zeros(len(d.x),bool)
        for fold in (range(d.fold.max()+1) if mode in ('few','retrain') else [-1]):
            ii,models,layers=train(data,p,mode,j,fold,tables)
            if mode=='retrain':
                refits[fold]=models
            assert not seen[ii].any()
            seen[ii]=True
            for layer in layers:
                if (mode,layer) not in results:
                    results[mode,layer]=np.full((2,len(d.x)),np.nan)
                if layer in models:
                    model,threshold=models[layer]
                    results[mode,layer][0,ii]=score(model,d.x[ii,:WIDTH[layer]])
                    results[mode,layer][1,ii]=threshold
        assert np.array_equal(np.flatnonzero(seen),d.rows(d.meta['role']>0,j))
    return results,refits


def avg(x):
    return np.mean(x) if len(x) else np.nan


def compare(tables,key,y,cluster,q,b,contrast):
    mask=np.isfinite(q+b)
    g=cluster[mask]
    z=y[mask]
    error=(b[mask]-z)**2-(q[mask]-z)**2
    u,i=np.unique(g,return_inverse=True)
    n=len(u)
    pos=len(set(g[z]))
    neg=len(set(g[~z]))
    limits=[np.nan]*2
    if n:
        weights=np.random.default_rng(202623).multinomial(n,[1/n]*n,size=2000)
        ct=np.bincount(i)
        sums=np.bincount(i,weights=error)
        limits=np.quantile((weights@sums)/(weights@ct),[.025,.975])
        for name,count,total in zip(u,ct,sums):
            tables['clusters'].append(packed(**key,contrast=contrast,cluster=name,n=count,total=total))
    tables['effects'].append(packed(**key,contrast=contrast,paired=len(z),clusters=n,pos=pos,neg=neg,
                       adequate=int(n>=10 and min(pos,neg)>=5),delta=avg(error),lo=limits[0],hi=limits[1]))


def metrics(y,q):
    ok=np.isfinite(q)
    return packed(n=len(y),served=ok.sum(),coverage=avg(ok),base=avg(y[ok]),brier=avg((q[ok]-y[ok])**2),
                  ap=ap(y[ok],q[ok]))


def evaluate(p,d,j,role,results,tables):
    runs=d.meta['role']==role
    ii=d.rows(runs,j)
    y=d.y[ii,j]>0
    g=d.meta['family' if d.public else 'rid'][d.run[ii]]
    key=dict(part=p,role=role,target=TARGETS[j])
    ref=results['retrain','simple'][0,ii]
    hist=results['retrain','history'][0,ii]
    for (mode,layer),(score_,threshold) in results.items():
        q=score_[ii]
        head=dict(**key,mode=mode,layer=layer)
        tables['risk'].append(dict(**head,**metrics(y,q)))
        if j>=2:
            jj=ii[emit(d.run[ii],d.k[ii],q>=threshold[ii])]
            hits=jj[d.y[jj,j]>0]
            n=d.events[runs,j-2].sum()
            first={}
            for i in hits:
                first.setdefault((d.run[i],d.k[i]+d.y[i,j]),int(d.y[i,j]))
            tables['alerts'].append(packed(**head,events=n,alerts=len(jj),hits=len(first),
                         precision=div(len(hits),len(jj)),recall=div(len(first),n),
                         repeat=div(len(hits)-len(first),len(jj)),false100=100*div(len(jj)-len(hits),d.sizes[runs].sum()),
                         median=np.median(list(first.values())) if first else np.nan))
        if mode=='retrain' and layer in ['simple','history','adapter']:
            x=d.x[ii]
            for typ,labels in [('phase',np.where(x[:,1]<=1/3,'early',np.where(x[:,1]<=2/3,'middle','late'))),
                               ('budget',np.where(x[:,0]<=6,'1-6',np.where(x[:,0]<=20,'7-20','21+'))),
                               ('action',np.array(VIEWS)[d.kind[ii]]),('family',d.meta['family'][d.run[ii]])]:
                for v in sorted(set(labels)):
                    z=labels==v
                    tables['slices'].append(dict(**head,axis=typ,value=v,**metrics(y[z],q[z])))
    compare(tables,key,y,g,hist,ref,'history/simple')
    for a,b in zip(list(WIDTH)[2:],list(WIDTH)[1:]):
        compare(tables,key,y,g,results['retrain',a][0,ii],results['retrain',b][0,ii],a+'/'+b)
    for mode in MODES[:-1]:
        compare(tables,key,y,g,hist,results[mode,'history'][0,ii],'retrain/'+mode)
        compare(tables,key,y,g,results[mode,'history'][0,ii],results[mode,'simple'][0,ii],mode+'-history/simple')
