"""Paired probability scores and game-clustered uncertainty for the prespecified cuts."""
import numpy as np
from cuts import digest,G,H,L,T,F
from predict import BASE,weight
from source21 import prev
rnd=prev.risk.rnd
EVENTS=dict(terminal=T,ever=F,gain=G,hold=H,loss=L)
WINDOWS=['all','step10','left10','first','change']


def bins(q):
    return np.minimum(4,(q*5).astype(int))


def ece(y,q):
    return rnd(abs(np.bincount(bins(q),q-y)).sum()/len(q)) if len(q) else ''


def compare(d,mode,ids,pools,tables):
    for view,ix in list(d.views(ids))+[('run_mean',ids)]:
        if not len(ix):
            continue
        methods={x:x for x in BASE}
        if view in d.labels:
            methods['matched']=view
        w=weight(d,ix,view=='run_mean')
        groups,rev=np.unique(d.cluster[ix],return_inverse=True)
        n=len(groups)
        info=dict(part=d.p,mode=mode,view=view,n=len(ix),runs=len(np.unique(d.run[ix])),groups=n)
        if view in WINDOWS:
            seed=int(digest('/'.join([d.p,mode,view])).hex()[:12],16)
            draws=np.random.default_rng(seed).multinomial(n,np.ones(n)/n,size=2000)
            denom=draws@np.bincount(rev,w)
        boot={}
        for name,model in methods.items():
            trend=[]
            for target,col in EVENTS.items():
                y=d.truth[ix,col]
                q=pools[model][ix,col]
                assert np.isfinite(q).all()
                cell=bins(q)
                residual=(q-y)*w
                sq=(q-y)**2
                ll=-np.log(np.maximum(1e-12,np.where(y==1,q,1-q)))
                err=abs(np.bincount(cell,residual)).sum()
                pos=len(np.unique(rev[y==1]))
                neg=len(np.unique(rev[y==0]))
                row=dict(**info,model=name,target=target,pos=pos,neg=neg,support=int(n>=10 and min(pos,neg)>=5),
                         observed=rnd(w@y),forecast=rnd(w@q),ece=rnd(err),brier=rnd(w@sq),nll=rnd(w@ll))
                tables['risk'].append(row)
                if target=='terminal' and view in WINDOWS:
                    mass=np.bincount(5*rev+cell,residual,minlength=5*n).reshape(n,5)
                    errors=abs(draws@mass).sum(1)/denom
                    brier=(draws@np.bincount(rev,w*sq))/denom
                    boot[name]=(row,errors,brier)
                if col in (G,H,L):
                    trend.append((pos,neg,err,w@sq,w@(ll*y)))
            pos,neg,ec,bs,ls=np.array(trend).T
            tables['risk'].append(dict(**info,model=name,target='trend',pos=int(pos.min()),neg=int(neg.min()),
               support=int(n>=10 and min(pos.min(),neg.min())>=5),observed='',forecast='',
               ece=rnd(ec.mean()),brier=rnd(bs.sum()),nll=rnd(ls.sum())))
        if not boot:
            continue
        pairs=[('run','recal'),('recal','point'),('run','point'),('point','phase'),('point','budget')]
        if 'matched' in boot:
            pairs.extend([('point','matched'),('run','matched')])
        for i,j in pairs:
            a,x,y=boot[i]
            b,u,v=boot[j]
            diff=dict(**info,base=i,rich=j,support=a['support'])
            for tag,values in [('ece',x-u),('brier',y-v)]:
                lo,hi=np.quantile(values,[.025,.975])
                diff.update({tag:rnd(a[tag]-b[tag]),tag+'_lo':rnd(lo),tag+'_hi':rnd(hi)})
            tables['effects'].append(diff)


def shock(d,pools,gate,tables):
    h=d.meta
    assert d.p=='B'
    base={(h['task'][i],int(h['k'][i])):i for i in np.flatnonzero((h['split']==3)&~h['branch'])}
    late={(h['task'][i],int(h['k'][i])):i for i in np.flatnonzero(h['branch'])}
    pairs=sorted(base.keys() & late.keys())
    for k in [29,30,31]:
        at=[s for s in pairs if s[1]==k]
        ix=np.array([base[s] for s in at],int)
        jx=np.array([late[s] for s in at],int)
        if k==29:
            assert {s for s in base if s[1]==k}==set(at)=={s for s in late if s[1]==k}
            for arr in [*d.x.values(),d.mask,*[pools[n] for n in BASE]]:
                np.testing.assert_allclose(arr[ix],arr[jx],atol=1e-10,rtol=0)
            assert np.array_equal(gate[ix],gate[jx])
        for s,i,j in zip(at,ix,jx):
            tables['pairs'].append(dict(task=s[0],k=k,base=rnd(pools['phase'][i,T]),late=rnd(pools['phase'][j,T]),
               y_base=int(d.truth[i,T]),y_late=int(d.truth[j,T]),read_base=int(gate[i]),read_late=int(gate[j])))
        for name,idx in [('regular',ix),('stress',jx)]:
            y=d.truth[idx,T]
            q=pools['phase'][idx,T]
            if len(idx):
                tables['stress'].append(dict(view='paired'+str(k),branch=name,n=len(idx),forecast=rnd(q.mean()),
                    observed=rnd(y.mean()),ece=ece(y,q),brier=rnd(((q-y)**2).mean()),passed=int(gate[idx].sum())))
