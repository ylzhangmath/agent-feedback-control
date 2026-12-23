"""Paired evaluation and uncertainty. Task-cluster weights are recomputed within each slice."""
import hashlib
from collections import defaultdict
import numpy as np
from joint20 import MODELS, probabilities, conflicts
from events import NAMES,T,F,F3,F10,F20,L,H,G,STATES
from cohorts import risk,m

TARGETS={'trend':slice(0,3),**{key:j for j,key in enumerate(NAMES)},'transient':8}
FOCUS=['trend','ever','terminal']
CONTRAST=[('simple','joint'),('repair','joint'),('joint','temp'),('joint','bias'),
          ('simple','bias'),('repair','bias'),('joint','history')]
rnd=risk.rnd


def average(y,p,component,w,idx,n):
    # Component is a column or the mutually exclusive three-class block.
    yt,pt=y[:,component],p[:,component]
    if yt.ndim==1:
        rows=[(yt,pt)]
        delta=(yt-pt)**2
        logloss=-np.log(np.clip(np.where(yt==1,pt,1-pt),1e-12,1))
    else:
        rows=list(zip(yt.T,pt.T))
        delta=np.sum((yt-pt)**2,axis=1)
        logloss=-np.log(np.clip((yt*pt).sum(axis=1),1e-12,1))
    cluster=np.bincount(idx,w*delta,minlength=n)*n
    return rows,cluster,w@logloss


def bins(actual,pred,w):
    idx=np.minimum((pred*5).astype(int),4)
    results=[]
    for j in range(5):
        selected=idx==j
        if not selected.any():
            continue
        total=w[selected].sum()
        f=(pred[selected]@w[selected])/total
        v=(actual[selected]@w[selected])/total
        results.append(dict(bin=j,count=int(selected.sum()),weight=rnd(total),forecast=rnd(f),
                         observed=rnd(v),gap=rnd(abs(f-v))))
    return results,sum(x['weight']*x['gap'] for x in results)


def calibration_audit(rows,index,n,w,boot):
    # Signed within-bin residual masses permit resampling independent task clusters
    # before taking absolute values. This is not a mean of task-specific ECEs.
    cluster_bins=[]
    for actual,pred in rows:
        cells=np.minimum((5*pred).astype(int),4)
        x=np.bincount(index*5+cells,weights=w*n*(pred-actual),minlength=5*n)
        cluster_bins.append(x.reshape(n,5))
    masses=np.column_stack(cluster_bins)
    estimate=np.abs(masses.mean(0)).sum()/len(rows)
    draw=np.abs(masses[boot].mean(1)).sum(1)/len(rows)
    return estimate,draw


def evaluate_slice(d,ids,pools,view,table,clusters):
    if not len(ids):
        return
    total=view=='all'
    y=d.truth[ids]
    y=np.column_stack([y,y[:,F]-y[:,T]])
    w=d.weight(ids)
    groups,index=np.unique(d.meta['task'][ids],return_inverse=True)
    n=len(groups)
    assert np.allclose(np.bincount(index,w),1/n)
    seed=int(hashlib.sha256(('joint20/'+d.p+'/'+view).encode()).hexdigest()[:12],16)
    boot=np.random.default_rng(seed).integers(n,size=(2000,n))
    for target in TARGETS if total else FOCUS:
        col=TARGETS[target]
        names=['gain','hold','loss'] if target=='trend' else [target]
        flags=np.atleast_2d(y[:,col].T)
        pos=min(len(set(index[v==1])) for v in flags)
        neg=min(len(set(index[v==0])) for v in flags)
        ok=n>=10 and min(pos,neg)>=5
        base=dict(part=d.p,target=target,view=view,n=len(ids),runs=len(set(d.run[ids])),
              groups=n,pos_groups=pos,neg_groups=neg,support=int(ok))
        models=MODELS+(['raw'] if total and target in ['by3','by10','by20','ever','terminal'] else [])
        errors={}
        cal_gap={}
        calibration_boot={}
        for model in models:
            if not total and model not in ['simple','repair','joint','temp','bias','history']:
                continue
            pred=pools[model][ids]
            if target=='transient':
                pred=np.column_stack([pred,np.clip(pred[:,F]-pred[:,T],0,1)])
            rows,loss,logloss=average(y,pred,col,w,index,n)
            errors[model]=loss
            ece=0.
            for name,(truth,estimate) in zip(names,rows):
                output,gap=bins(truth,estimate,w)
                ece+=gap/len(rows)
                if total and target!='trend':
                    table['bins'].extend(dict(part=d.p,target=name,model=model,**v) for v in output)
            top=''
            if target=='trend':
                output,gap=bins((np.argmax(y[:,:3],1)==np.argmax(pred[:,:3],1)).astype(int),
                                 np.max(pred[:,:3],1),w)
                top=rnd(gap)
                if total:
                    table['bins'].extend(dict(part=d.p,target='top',model=model,**v) for v in output)
            cal_gap[model]=ece
            if total and target in FOCUS:
                central,uncertain=calibration_audit(rows,index,n,w,boot)
                assert abs(central-ece)<1e-6
                calibration_boot[model]=uncertain
                cl,ch=np.quantile(uncertain,[.025,.975])
                table['calibration'].append(dict(part=d.p,target=target,model=model,ece=rnd(central),
                                                 lo=rnd(cl),hi=rnd(ch)))
            table['risk'].append(dict(**base,model=model,brier=rnd(loss.mean()),nll=rnd(logloss),
              ece=rnd(ece),top_ece=top,observed='' if len(rows)>1 else rnd(w@rows[0][0]),
              forecast='' if len(rows)>1 else rnd(w@rows[0][1])))
        if total:
            for j,key in enumerate(groups):
                clusters.append(dict(part=d.p,task=str(key),target=target,**{s:rnd(a[j]) for s,a in errors.items()}))
        for a,b in CONTRAST+([('raw','repair')] if 'raw' in errors else []):
            diff=errors[a]-errors[b]
            lo,hi=np.quantile(diff[boot].mean(axis=1),[.025,.975])
            if calibration_boot:
                cl,ch=np.quantile(calibration_boot[a]-calibration_boot[b],[.025,.975])
                table['cal_delta'].append(dict(part=d.p,target=target,base=a,rich=b,
                   ece_drop=rnd(cal_gap[a]-cal_gap[b]),lo=rnd(cl),hi=rnd(ch)))
            table['effects'].append(dict(**base,base=a,rich=b,delta=rnd(diff.mean()),lo=rnd(lo),hi=rnd(hi),
               ece_drop=rnd(cal_gap[a]-cal_gap[b]),wins=int((diff>1e-10).sum())))


def assess(d):
    rows=defaultdict(list)
    by_task=[]
    points=[]
    ids,pools,fits=probabilities(d)
    rows['fits'].extend(fits)
    for model,p in pools.items():
        stats=conflicts(d,ids,p)
        if model not in ('raw','repair'):
            assert not stats['violations']
        assert np.isfinite(p[ids]).all()
        rows['checks'].append(dict(part=d.p,model=model,**stats))
    assert not conflicts(d,ids,d.truth)['violations']
    views={'all':ids}
    for j,name in enumerate(['1-3','4-10','11-20','21+']):
        views[name]=ids[d.region[ids]==j]
    first=np.unique(d.run[ids],return_index=True)[1]
    views['first']=ids[first]
    if d.p in 'ABCM':
        for name in sorted(set(d.meta['d'][ids])):
            views[name]=ids[d.meta['d'][ids]==name]
    for name,ix in views.items():
        evaluate_slice(d,ix,pools,name,rows,by_task)
    for group,ix in ([('test',ids)] if d.p in 'OSX' else [
         ('train',np.flatnonzero(d.fold==0)),('cal',np.flatnonzero(d.fold==1)),('test',ids)]):
        w=d.weight(ix)
        a=d.truth[ix]
        rows['samples'].append(dict(part=d.p,role=group,n=len(ix),runs=len(set(d.run[ix])),
           groups=len(set(d.cluster[ix])),**{s:int(a[:,j].sum()) for j,s in enumerate(NAMES)},
           transient=int((a[:,F]-a[:,T]).sum()),ever_rate=rnd(w@a[:,F]),terminal_rate=rnd(w@a[:,T])))
    if d.p in 'ABCM':
        for i in ids:
            points.append(dict(part=d.p,rid=str(d.meta['rid'][i]),k=int(d.meta['k'][i]),left=int(d.left[i]),
                floor=int(d.meta['floor'][i]),one=int(d.meta['one'][i]),label=STATES[d.code[i]],
                **{name:[rnd(x) for x in pool[i]] for name,pool in pools.items()}))
    return rows,by_task,points
