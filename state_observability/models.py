"""Nested group cross-validation. Single candidate list and single outer split per source."""
from prepare import *
from itertools import combinations
from time import monotonic
K=(0,1,3,5,9)
def groups(g):return 'RFP' if g=='software' else 'ZGRFP'
def levels(g):return LEVELS+(['words'] if g=='public' else [])
def codes(s):
    return [''.join(v) for r in range(len(s)+1) for v in combinations(s,r)]
def build_design(group):
    a=dict(np.load(DATA/(group+'.npz')))
    features=stack(*a.values())
    ix={};j=0
    for key,b in a.items():
        ix[key]=np.arange(j,j+b.shape[1])
        j+=b.shape[1]
    def idx(keys):return np.concatenate([ix[k] for k in keys]) if keys else np.array([],int)
    masks={}
    for level in levels(group):
        obs=['x0','x1','x3'] if level=='words' else ['x'+str(r) for r in range(1+int(level[-1]))]
        for k in K:
            opts=groups(group) if k>1 else groups(group).replace('G','').replace('R','') if k else ''
            for key in codes(opts):
                if k and not key or k>1 and key=='Z':continue
                blocks=[letter if letter=='Z' else letter+str(k) for letter in key]
                masks[level+'.'+str(k)+key]=dict(l=level,k=k,g=key,cols=idx(obs+blocks),n=len(idx(blocks)))
        if group!='software':
            for key in ['age','rise']:
                masks[level+'.'+key]=dict(l=level,k=9,g='G',cols=idx(obs+[key]),n=1)
    return features,masks
def selection(group,lev):
    yield 'best',lambda m:True
    for k in K:yield 'k'+str(k),lambda m,k=k:m['k']<=k
    for k in range(1,len(groups(group))):yield 'n'+str(k),lambda m,k=k:len(m['g'])<=k
    for j in groups(group):yield 'no'+j,lambda m,j=j:j not in m['g']
    if group!='software':yield 'noZG',lambda m:not set(m['g']).intersection('ZG')
def fixed(group):
    full=groups(group)
    keys={'now':'0','past':'9'+full,'one':'1'+full.replace('G','').replace('R',''),
          'three':'3'+full,'five':'5'+full,'path':'9RFP'}
    for j in groups(group):
        keys['only'+j]=('1' if j=='Z' else '9')+j
        keys['omit'+j]='9'+full.replace(j,'')
    if group!='software':keys.update(age='age',rise='rise',trends='9GRFP',scores='9ZG')
    return keys
def standard(x,a,w):
    train=x[a]
    mu=w@train
    sd=np.maximum(.05,np.sqrt(w@((train-mu.astype('f'))**2))).astype('f')
    return np.clip((x-mu.astype('f'))/sd,-5,5)
def estimate(x,masks,y,tr,w,te,penalty=.04):
    z=standard(x,tr,w)
    mu=w@z[tr];z-=mu.astype('f')
    u=z[tr];v=w@y[tr]
    gram=(u.T@(u*w.astype('f')[:,None])).astype(float)
    gram=(gram+gram.T)*.5+penalty*np.eye(u.shape[1])
    rhs=u.T@(w*(y[tr]-v))
    coef=np.zeros((x.shape[1],len(masks)),'f')
    for j,m in enumerate(masks.values()):
        c=m['cols']
        coef[c,j]=np.linalg.solve(gram[np.ix_(c,c)],rhs[c])
    out=z[te]@coef
    out+=float(v)
    return np.clip(out,0,1)
def run(group):
    start=monotonic()
    d=base(group);x,masks=build_design(group)
    folds=split(d,'task');y=d['y']
    names=list(masks)
    keys={k:j for j,k in enumerate(names)}
    wgt={}
    for f in range(4):
        tr=np.flatnonzero(folds!=f)
        wgt[f]=np.zeros(len(y))
        wgt[f][tr]=weights(d,tr)
    assert x.shape[0]==len(y)
    print(group,len(y),len(names),x.shape[1],flush=True)
    # Each pair of omitted folds is used in both outer/validation directions.
    valid={}
    for i,j in combinations(range(4),2):
        a=np.flatnonzero((folds!=i)&(folds!=j))
        b=np.flatnonzero((folds==i)|(folds==j))
        q=estimate(x,masks,y,a,weights(d,a),b)
        for outer,val in [(i,j),(j,i)]:
            m=folds[b]==val;t=b[m]
            valid[outer,val]=wgt[outer][t]@((q[m]-y[t,None])**2)
        del q
        print('inner',i,j,round(monotonic()-start,2),flush=True)
    # Pool the validation folds by their outer-training total weights.
    pred={};records=[];audit=[]
    for i in range(4):
        train=np.flatnonzero(folds!=i);test=np.flatnonzero(folds==i)
        assert not set(d['_task'][train])&set(d['_task'][test])
        cost=sum(valid[i,v] for v in range(4) if i!=v)
        def pick(ok):
            return min((k for k,m in masks.items() if ok(m)),key=lambda k:(cost[keys[k]],masks[k]['k'],masks[k]['n'],k))
        choices={'common':pick(lambda m:m['l'] in LEVELS)}
        for level in levels(group):
            for key,ok in selection(group,level):
                choices[level+'_'+key]=pick(lambda m:m['l']==level and ok(m))
                if level in LEVELS:
                    choices[level+'_up'+key]=pick(lambda m:m['l'] in LEVELS[:LEVELS.index(level)+1] and ok(m))
            for key,suffix in fixed(group).items():
                choices[level+'_'+key]=level+'.'+suffix
        for key,v in choices.items():
            m=masks[v]
            records.append(dict(fold=i,policy=key,chosen=v,k=m['k'],groups=m['g'],columns=m['n'],validation=cost[keys[v]]))
        for key,m in masks.items():
            audit.append(dict(fold=i,candidate=key,validation=cost[keys[key]]))
        selected={k:m for k,m in masks.items() if k in set(choices.values())}
        where={k:j for j,k in enumerate(selected)}
        q=estimate(x,selected,y,train,weights(d,train),test)
        for key,name in choices.items():
            pred.setdefault(key,np.full(len(y),np.nan,'f'))[test]=q[:,where[name]]
        pred.setdefault('base',np.zeros(len(y),'f'))[test]=weights(d,train)@y[train]
        print('outer',i,choices['common'],round(monotonic()-start,2),flush=True)
    assert all(np.isfinite(v).all() for v in pred.values())
    write(OUT/(group+'_selection.csv'),records)
    write(OUT/(group+'_inner.csv'),audit)
    np.savez_compressed(OUT/(group+'_pred.npz'),folds=folds,**pred)
if __name__=='__main__':
    for group in sys.argv[1:]:run(group)
