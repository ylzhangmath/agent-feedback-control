"""Four-fold cross-fitting. No prediction can use labels from the outer test fold."""
from work import *
from extract import DATA
import numpy as np
from itertools import combinations
from time import monotonic
import csv,sys
OUT=BASE/'results'
OUT.mkdir(exist_ok=True)
GR='GRFP'
SETS=[''.join(g) for n in range(5) for g in combinations(GR,n)]
FULL='S'+GR
def write(path,rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader();w.writerows(rows)
def encode(v):return np.unique(v,return_inverse=True)[1]
def onehot(v):return np.eye(max(v)+1,dtype='f')[v]
def weights(d,ix):
    # Marginalize windows inside each episode, episodes in task, tasks in domain.
    a,b,c=(d[k][ix] for k in ('_rid','_task','_kind'))
    run_n=np.bincount(a)[a]
    ones=1/run_n
    task_n=np.bincount(b,ones)[b]
    base=ones/task_n
    w=base/np.bincount(c,base)[c]
    return w/w.sum()
def load(name):
    d=dict(np.load(DATA/(name+'.npz'),allow_pickle=False))
    for k in ('rid','task','kind','agent'):d['_'+k]=encode(d[k])
    assert len(set(zip(d['_task'],d['_kind'])))==1+d['_task'].max()
    assert len(set(zip(d['_rid'],d['_task'])))==1+d['_rid'].max()
    return d
def split(d,mode):
    if mode=='family':return d['_kind']
    if mode=='agent':
        return np.array([int(sha(('agent7',int(i)))[:10],16)%4 for i in range(1+d['_agent'].max())])[d['_agent']]
    ids=np.zeros(d['_task'].max()+1,int)
    for family in sorted(set(d['kind'])):
        tasks=sorted(set(d['task'][d['kind']==family]),key=lambda x:sha(('outer7',str(x))))
        for j,k in enumerate(tasks):
            ids[d['_task'][np.argmax(d['task']==k)]]=j%4
    return ids[d['_task']]
def designs(d,short):
    parts={c:d[c] for c in 'BACVXGRFPMHTUNQD'}
    parts['K']=onehot(d['_kind'])
    parts['W']=onehot(d['_agent'])
    # Shared observation of identity. Rare model indicators capped in standardization.
    basic='KWB'
    s=basic+'CV'
    models={'baseline':basic,'surface':basic+'AV'}
    models.update({'S'+g:s+g for g in SETS})
    if short:models={'S':s,FULL:s+GR}
    else:
        for k,c in dict(memory='M',long='H',short='T',shuffled='U',noise='N',two='Q',six='D',fine='X',fine_L='X'+GR).items():
            models[k]=s+c
        if len(np.unique(d['agent']))>1:
            models['unscored']=basic+'C'
            models['unscored_L']=basic+'CRFP'
        else:
            models['thin']=basic+'V'
            models['thin_L']=basic+'V'+GR
        for lam in ('weak','strong'):
            models[lam]=s;models[lam+'_L']=s+GR
    blocks=[c for c in parts if any(c in v for v in models.values())]
    X=np.ascontiguousarray(np.column_stack([parts[c] for c in blocks]),dtype='f')
    idx=np.array([c for c in blocks for _ in range(parts[c].shape[1])])
    cols=[np.r_[0,1+np.flatnonzero(np.isin(idx,list(v)))] for v in models.values()]
    return list(models),X,cols
def fit_many(raw,y,w,idx,test,names,columns,rounds=160):
    x=raw[idx]
    mu=w@x
    sd=np.sqrt(w@((x-mu.astype('f'))**2))
    sd=np.maximum(sd,.05).astype('f');mu=mu.astype('f')
    def design(x):
        z=np.clip((x-mu)/sd,-5,5)
        return np.ascontiguousarray(np.column_stack([np.ones(len(x),'f'),z]),dtype='f')
    X=design(x)
    gram=X.T@(X*(w*.25).astype('f')[:,None])
    inv=[];reg=[]
    for name,c in zip(names,columns):
        penalty=(.005 if name.startswith('weak') else .08 if name.startswith('strong') else .02)
        M=gram[np.ix_(c,c)].astype(float)
        M[1:,1:]+=penalty*np.eye(len(c)-1)
        inv.append(np.linalg.inv(M))
        reg.append(penalty)
    coef=np.zeros((X.shape[1],len(names)),'f')
    mean=np.clip(w@y[idx],.01,.99)
    coef[0]=math.log(mean/(1-mean))
    wt=w.astype('f')[:,None]
    target=y[idx,None].astype('f')
    reg=np.array(reg,dtype='f')
    # A global curvature upper bound for the weighted Bernoulli loss, no line search.
    for _ in range(rounds):
        fitted=X@coef
        np.negative(fitted,out=fitted);np.exp(fitted,out=fitted)
        fitted+=1.;np.reciprocal(fitted,out=fitted)
        fitted-=target;fitted*=wt
        grad=X.T@fitted
        grad[1:]+=reg*coef[1:]
        norms=[]
        for j,c in enumerate(columns):
            residual=grad[c,j]
            norms.append(abs(residual).max())
            coef[c,j]-=inv[j]@residual
        if max(norms)<2e-6:break
    z=design(raw[test])@coef
    return 1/(1+np.exp(-np.clip(z,-40,40))),max(norms)
def cv(group,mode='task',target='y'):
    d=load(group)
    folds=split(d,mode);y=d[target]
    names,x,cols=designs(d,mode!='task' or target!='y')
    ans={k:np.zeros(len(y),'f') for k in names}
    ans['base_rate']=np.zeros(len(y),'f')
    start=monotonic(); logs=[]
    for fold in sorted(set(folds.tolist())):
        train=np.flatnonzero(folds!=fold);test=np.flatnonzero(folds==fold)
        assert len(train) and len(test)
        if mode=='task':
            assert not set(d['_task'][train])&set(d['_task'][test])
        w=weights(d,train)
        ans['base_rate'][test]=w@y[train]
        pred,grad=fit_many(x,y,w,train,test,names,cols)
        for k,a in zip(names,pred.T):ans[k][test]=a
        if 'SR' in names:
            # Rotating validation fold, disjoint from training and external test.
            m=len(SETS)
            sub=np.flatnonzero((folds!=fold)&(folds!=(fold+1)%4))
            valid=np.flatnonzero(folds==(fold+1)%4)
            sel_names=['S'+s for s in SETS]
            subcols=[cols[names.index(k)] for k in sel_names]
            valid_pred,err=fit_many(x,y,weights(d,sub),sub,valid,sel_names,subcols)
            loss=weights(d,valid)@((valid_pred-y[valid,None])**2)
            choices={'best':SETS,'cheap':[s for s in SETS if len(s)<=1]}
            choices.update({'no'+g:[s for s in SETS if g not in s] for g in GR})
            for tag,opts in choices.items():
                pick=min(opts,key=lambda s:loss[SETS.index(s)])
                ans.setdefault(tag,np.zeros(len(y),'f'))[test]=ans['S'+pick][test]
                logs.append(dict(fold=fold,choice=tag,selected='S'+pick,validation=float(loss[SETS.index(pick)])))
        print(group,mode,target,fold,len(test),round(grad,7),round(monotonic()-start,1),flush=True)
    suffix=group+'_'+mode+'_'+target
    if logs:write(OUT/(suffix+'_selection.csv'),logs)
    assert all(np.isfinite(a).all() for a in ans.values())
    np.savez_compressed(OUT/(suffix+'.npz'),folds=folds,**ans)
if __name__=='__main__':
    for group in sys.argv[1:]:
        cv(group)
        if group!='pilot':
            cv(group,'family')
            if group=='public':cv(group,'agent')
            else:cv(group,'task','new')
