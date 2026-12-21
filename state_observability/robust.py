"""Fixed-history comparisons with alternative readouts and R7 endpoint convention."""
from models import *
from fit import fit_many
def run(group):
    d=base(group);folds=split(d,'task')
    x,mask=build_design(group);y=d['y']
    ids={}
    for l in LEVELS:
        for key,suff in fixed(group).items():
            if key in ('now','past','onlyZ','omitG','path','three','five','age','onlyP','trends'):
                ids[l+'_'+key]=mask[l+'.'+suff]['cols']
    if group!='software':
        # R7 includes t in the event window. Use only when t supplies the necessary score.
        c=np.arange(x.shape[1],x.shape[1]+sum(d[k].shape[1] for k in 'GRFP'))
        x=stack(x,*[d[k] for k in 'GRFP'])
        for l in ('S2','S3'):ids[l+'_bridge']=np.r_[ids[l+'_now'],c]
    used,rev=np.unique(np.concatenate(list(ids.values())),return_inverse=True)
    ids={k:np.searchsorted(used,v) for k,v in ids.items()}
    x=x[:,used].copy()
    pred={}
    def keep(name,values):pred.setdefault(name,np.zeros(len(y),'f'))[test]=values
    for f in range(4):
        train=np.flatnonzero(folds!=f);test=np.flatnonzero(folds==f)
        w=weights(d,train)
        p,e=fit_many(x,y,w,train,test,list(ids),[np.r_[0,1+c] for c in ids.values()])
        print(group,'logistic',f,round(e,7),flush=True)
        for k,v in zip(ids,p.T):keep('log_'+k,v)
        # Fixed-width nonlinear readout with shared random projection of identical fields.
        z=standard(x,train,w)
        projection=np.random.default_rng(8100+f).normal(size=(x.shape[1],128)).astype('f')
        for label,ix in ids.items():
            if label.split('_')[1] not in ('now','past','onlyZ','omitG','onlyP','three','five','path'):continue
            U=np.ascontiguousarray(z[:,ix])
            scale=np.sqrt(w@np.sum(U[train]**2,axis=1))
            U/=scale
            W=stack(U,np.maximum(0,U@projection[ix])*np.sqrt(2/128))
            W-=(w@W[train]).astype('f')
            m=w@y[train]
            V=W[train]
            gram=V.T@(V*w.astype('f')[:,None])
            b=np.linalg.solve(gram+.002*np.eye(gram.shape[0]),V.T@(w*(y[train]-m)))
            keep('non_'+label,np.clip(m+W[test]@b,0,1))
        print(group,'relu',f,flush=True)
    np.savez_compressed(OUT/(group+'_robust.npz'),**pred)
if __name__=='__main__':
    for g in sys.argv[1:]:run(g)
