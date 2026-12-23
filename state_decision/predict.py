"""Joint predictions and calibration. The audit fold is never used for fitting."""
import numpy as np
from source21 import events,fit,calibrate,tilt,distribution,conflicts
from events import READ, BLOCKS

BASE=('run','recal','point','phase','budget')


def weight(d,ids,equal_run=False):
    w=np.ones(len(ids))
    if equal_run:
        w/=np.bincount(d.run[ids])[d.run[ids]]
    return w/w.sum()


def train_model(d,ids,equal_run):
    x=np.column_stack([d.x[k] for k in BLOCKS['joint']]).astype(float)
    x=x[:,np.ptp(x[ids],axis=0)>0]
    w=weight(d,ids,equal_run)
    mu=w@x[ids]
    sd=np.maximum(.05,np.sqrt(w@((x[ids]-mu)**2)))
    x=np.column_stack([np.ones(len(x)),np.clip((x-mu)/sd,-6,6)])
    coef,(steps,grad)=fit(x[ids],d.mask[ids],d.code[ids],w)
    return x@coef,steps,grad


def forecast(d,mode,tables):
    n=len(d.code)
    fold=np.full(n,-1)
    seen=np.zeros(n,bool)
    models=BASE+tuple(d.labels)
    pools={k:np.full((n,8),np.nan) for k in models}
    fallback={k:np.zeros(n,bool) for k in models}
    for j,(train,cal,audit,test) in d.splits(mode):
        assert (fold[test]<0).all()
        fold[test]=j
        seen[test]=np.isin(d.meta['game'][test],np.unique(d.meta['game'][audit]))
        if not d.public:
            assert seen[test].all() and not np.isin(d.unit[test],d.unit[audit]).any()
        info=dict(part=d.p,mode=mode,fold=j)
        for name,ids in zip(['train','cal','audit','test'],[train,cal,audit,test]):
            tables['splits'].append(dict(**info,role=name,points=len(ids),runs=len(np.unique(d.run[ids])),
                                        units=len(np.unique(d.unit[ids])),groups=len(np.unique(d.cluster[ids]))))
        draw=np.concatenate([audit,test])
        check={k:np.full((n,8),np.nan) for k in ['phase',*d.labels]}

        def apply(model,zone,selector,prior=None):
            fit_ids=cal[selector[cal]]
            units=len(np.unique(d.unit[fit_ids]))
            revert=prior is not None and units<8
            if revert:
                param,loops,norm=prior,0,0.
            else:
                param,(loops,norm)=calibrate(scores[fit_ids],d.mask[fit_ids],d.code[fit_ids],
                                            weight(d,fit_ids,model=='run'),units,True)
            ix=draw[selector[draw]]
            q=distribution(tilt(scores[ix],param),d.mask[ix])
            assert np.allclose(q.sum(1),1) and not np.any(q[~d.mask[ix]]) and (q>=0).all()
            p=q@READ
            selected=fold[ix]==j
            pools[model][ix[selected]]=p[selected]
            fallback[model][ix[selected]]=revert
            if model in check:
                check[model][ix[~selected]]=p[~selected]
            tables['fits'].append(dict(**info,model=model,zone=zone,cal_points=len(fit_ids),cal_units=units,
                fallback=int(revert),train_steps=steps,train_grad=round(float(grad),9),steps=loops,
                grad=round(float(norm),9),parameters=' '.join(f'{v:.9g}' for v in param)))
            return param

        yes=np.ones(n,bool)
        scores,steps,grad=train_model(d,train,True)
        apply('run','all',yes)
        apply('recal','all',yes)
        scores,steps,grad=train_model(d,train,False)
        global_param=apply('point','all',yes)
        for name,tag,size in [('phase',d.phases,3),('budget',d.budget,4)]:
            for k in range(size):
                apply(name,k,tag==k,global_param)
        for label,where in d.labels.items():
            apply(label,'same',where,global_param)
        for model in models:
            ix=test if model in BASE else test[d.labels[model][test]]
            assert np.isfinite(pools[model][ix]).all()
            result=conflicts(d,ix,pools[model])
            assert not result['violations']
            tables['checks'].append(dict(**info,model=model,**result))
        yield j,audit,test,check,pools,fallback,seen,fold
    assert np.array_equal(fold>=0,np.ones(n,bool) if d.public else d.meta['split']>=3)
