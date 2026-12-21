"""Additional robustness checks after seeing primary scores. No search over hyperparameters."""
from followup import *
from collections import Counter
import re
def cluster(k):
    if k.startswith('ALF'):return re.sub('(Seen|Unseen)$','',k)
    for pat in ['TWCooking','TWXSimon','ScienceWorldChemistry','ScienceWorldFind','ScienceWorldGrow','ScienceWorldIdentify','ScienceWorldInclined','ScienceWorldLifespan','ScienceWorldMeasure','ScienceWorldMendelian','ScienceWorldPower','ScienceWorldTest']:
        if k.startswith(pat):return pat
    if k in ['ScienceWorldBoil','ScienceWorldMelt','ScienceWorldFreeze','ScienceWorldChangeTheStateOfMatterOf']:return 'ScienceWorldState'
    return k
def clusters(d):
    task=np.array([cluster(k) for k in d['task']])
    c=dict(d,task=task,_task=encode(task))
    # Group by broad template, preserving the original scoring weights in fit.
    totals=Counter(set(zip(c['kind'],task)))
    new=split(c,'task')
    assert len(set(zip(task,new)))==len(set(task))
    rows=[]
    for k in np.unique(d['task']):
        i=int(np.argmax(d['task']==k))
        rows.append(dict(task=k,cluster=task[i],fold=new[i]))
    write(OUT/'public_clusters.csv',rows)
    print('clusters',len(totals))
    names,x,cols=designs(d,True)
    pred={k:np.zeros(len(task)) for k in names}
    for j in range(4):
        a=np.flatnonzero(new!=j);b=np.flatnonzero(new==j)
        p,_=fit_many(x,d['y'],weights(d,a),a,b,names,cols)
        for key,v in zip(names,p.T):pred[key][b]=v
    np.savez_compressed(OUT/'public_clusters.npz',**pred,folds=new)
    out=[]
    for scope,v in [('names',d),('templates',c)]:
        z=compare(v,pred,[('S',FULL)],subsets=[('all',np.ones(len(task),bool))]+[('kind/'+k,d['kind']==k) for k in sorted(set(d['kind']))])
        for row in z:row['weight']=scope
        out+=z
    write(OUT/'public_cluster_check.csv',out)
    print([(r['weight'],r['section'],r['tasks'],round(r['delta'],5)) for r in out])
def nonlinear(group,d):
    # Fixed random ReLU features, ridge least squares, clipped probabilities.
    # Both designs use an identical width and the same weight matrix for S.
    xs=np.column_stack([d['B'],d['C'],d['V'],onehot(d['_kind']),onehot(d['_agent'])])
    xl=np.column_stack([d[k] for k in GR])
    y=d['y']
    folds=split(d,'task')
    pred={k:np.zeros(len(y)) for k in ('S','SG',FULL)}
    for fold in range(4):
        a=np.flatnonzero(folds!=fold);b=np.flatnonzero(folds==fold)
        w=weights(d,a)
        def scale(x):
            m=w@x[a];sd=np.sqrt(w@((x[a]-m)**2))
            return np.clip((x-m)/np.maximum(.05,sd),-5,5).astype('f')
        def projection(v):
            A=rng.standard_normal((v.shape[1],192)).astype('f')
            return v@A
        rng=np.random.default_rng(7217)
        s=scale(xs);l=scale(xl)
        hs=projection(s)
        size=d['G'].shape[1]
        hg=projection(l[:,:size]);hr=projection(l[:,size:])
        for k,extra,h in [('S',l[:,:0],hs),('SG',l[:,:size],hs+hg),(FULL,l,hs+hg+hr)]:
            x=np.column_stack([s,extra])
            norm=np.sqrt(w@np.sum(x[a]**2,axis=1))
            z=np.column_stack([x/norm,np.maximum(0,h/norm)*math.sqrt(2/192)])
            z-=w@z[a];init=w@y[a]
            X=z[a];lhs=X.T@(X*w.astype('f')[:,None])
            rhs=X.T@(w*(y[a]-init))
            coef=np.linalg.solve(lhs+.002*np.eye(lhs.shape[0]),rhs)
            pred[k][b]=np.clip(init+z[b]@coef,0.,1.)
        print(group,fold,flush=True)
    np.savez_compressed(OUT/(group+'_nonlinear.npz'),**pred,folds=folds)
    rows=compare(d,pred,[('S',FULL),('SG',FULL)])
    write(OUT/(group+'_nonlinear.csv'),rows)
    print(rows[:2])
if __name__=='__main__':
    for g in sys.argv[1:]:
        d=load(g)
        if g=='public':clusters(d)
        nonlinear(g,d)

