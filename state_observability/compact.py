"""Exploratory online summaries, snapshot substitutions and noise controls."""
from tables import *
from features import duration
def online(g,d):
    vals=[];i=0
    for row in streams(g):
        prev=None;up=0.;down=0.;same=None
        writers=checks=switch=0.
        for t,e in enumerate(row['events'],1):
            evaluate=(t%10==0 and t<len(row['events']))
            this=e[4]
            if evaluate:
                assert row['rid']==d['rid'][i] and t==d['step'][i]
                if g=='software':vals.append([writers,checks,switch])
                else:entry=[min(9,same[1]),up,down]
                i+=1
            if prev is not None:
                up=.8*up+.2*(this>prev[4]);down=.8*down+.2*(this<prev[4])
                switch=.8*switch+.2*(e[2]!=prev[2])
            writers=.8*writers+.2*(e[2]==1)
            checks=.8*checks+.2*(e[2]==2)
            same=duration(same,this)
            if evaluate and g!='software':
                vals.append(entry+[same[1],up,down])
                assert same[1]==round(d['G'][i-1,3]*10)
            prev=e
    assert i==len(d['y'])
    W=np.asarray(vals,'f')
    if g!='software':assert np.allclose(W[:,0],np.load(DATA/(g+'.npz'))['age'][:,0]*9)
    return W
def compare_extra(g,d,q,name,forms):
    names=list(q)
    loss=np.column_stack([(v-d['y'])**2 for v in q.values()])
    rows=[]
    for sec,sub in strata(d,g):
        ix=np.flatnonzero(sub)
        if not ix.size:continue
        m,fam,ids=task_table(d,ix,loss)
        h=fields(d,sec,ix,ids)
        point,draw=stats(fam,m)
        a=[names.index(k) for k,r in forms]
        b=[names.index(r) for k,r in forms]
        v=point[a]-point[b]
        lo,hi=np.quantile(draw[:,a]-draw[:,b],[.025,.975],axis=0)
        for j,(l,r) in enumerate(forms):
            rows.append(dict(**h,left=l,right=r,a=point[a[j]],b=point[b[j]],delta=v[j],lo=lo[j],hi=hi[j]))
    write(OUT/(g+name+'.csv'),rows)
def run(g):
    d=base(g);x,m=build_design(g);f=split(d,'task');y=d['y']
    p=dict(np.load(OUT/(g+'_pred.npz')))
    s=online(g,d)
    extra={'s':s}
    if g=='executions':
        c=d['C']
        extra['currentZ']=c[:,[11,9,14,13,20,17]]
    idx={};i=x.shape[1]
    for k,a in extra.items():idx[k]=np.arange(i,i+a.shape[1]);i+=a.shape[1]
    x=stack(x,*extra.values())
    forms=[];q={};masks={}
    def add(l,label,cols):
        key=l+'_'+label
        masks[key]=dict(cols=np.r_[m[l+'.0']['cols'],cols])
        forms.extend([(l+'_now',key),(key,l+'_past')])
    for l in LEVELS:
        for k in ('now','past'):q[l+'_'+k]=p[l+'_'+k]
        if g=='software':
            add(l,'smoothOps',idx['s'])
        else:
            add(l,'pre',idx['s'][:3])
            if l in ['S2','S3']:
                add(l,'duration',idx['s'][3:4])
                add(l,'up',idx['s'][4:5])
                add(l,'duration_up',idx['s'][3:5])
                add(l,'duration_up_down',idx['s'][3:])
                q[l+'_priorDuration']=p[l+'_age']
                forms.append((l+'_priorDuration',l+'_duration'))
                forms.append((l+'_duration_up',l+'_duration'))
                forms.append((l+'_duration_up','common'))
        if g=='executions':
            ids=m[l+'.1Z']['cols'][-6:]
            add(l,'oldCounts',ids[:2]);add(l,'oldContext',ids[2:])
            if l=='S0':
                add(l,'matchedNow',idx['currentZ']);add(l,'matchedOld',ids)
                add(l,'matchedBoth',np.r_[idx['currentZ'],ids])
                forms.extend([('S0_matchedNow','S0_matchedBoth'),('S0_matchedOld','S0_matchedBoth')])
    q['common']=p['common']
    for i in range(4):
        tr=np.flatnonzero(f!=i);te=np.flatnonzero(f==i)
        pred=estimate(x,masks,y,tr,weights(d,tr),te)
        for key,v in zip(masks,pred.T):q.setdefault(key,np.zeros(len(y),'f'))[te]=v
    # Equal-sized uninformative additions to S0, averaged losses over 5 fixed random seeds.
    diff=len(m['S3.0']['cols'])-len(m['S0.0']['cols'])
    loss=np.zeros((len(y),2))
    for j in range(5):
        noise=np.random.default_rng(8750+j).normal(size=(len(y),diff)).astype('f')
        a=stack(x,noise)
        sub={k:dict(cols=np.r_[m['S0.'+k]['cols'],np.arange(x.shape[1],a.shape[1])]) for k in ['0','9'+groups(g)]}
        for i in range(4):
            tr=np.flatnonzero(f!=i);te=np.flatnonzero(f==i)
            est=estimate(a,sub,y,tr,weights(d,tr),te)
            loss[te]+=(est-y[te,None])**2/5
    compare_extra(g,d,q,'_compact',forms)
    np.savez_compressed(OUT/(g+'_compact.npz'),**{k:q[k] for k in masks})
    stats0=[]
    for ix,k in enumerate(['now','past']):
        orig=(p['S0_'+k]-y)**2
        final=(p['S3_'+k]-y)**2
        z,kind,_=task_table(d,np.arange(len(y)),np.column_stack([orig,loss[:,ix],final]))
        avg,_=stats(kind,z)
        stats0.append(dict(inputs=k,S0=avg[0],S0_noise=avg[1],S3=avg[2]))
    write(OUT/(g+'_noise.csv'),stats0)
    print(g,stats0,flush=True)
def cluster():
    g='public';d=base(g)
    from stress import cluster
    task=np.array([cluster(v) for v in d['task']])
    c=dict(d,task=task,_task=encode(task));folds=split(c,'task')
    assert len(set(zip(task,folds)))==len(set(task))==27
    x,m=build_design(g)
    sel={l+'_'+k:m[l+'.'+suff] for l in LEVELS for k,suff in fixed(g).items()
                          if k in ('now','past','omitG','path','three','five')}
    q={}
    for i in range(4):
        tr=np.flatnonzero(folds!=i);te=np.flatnonzero(folds==i)
        pred=estimate(x,sel,d['y'],tr,weights(c,tr),te)
        for k,v in zip(sel,pred.T):q.setdefault(k,np.zeros(len(task),'f'))[te]=v
    contrasts(g,c,q,[''],'_templates')
if __name__=='__main__':
    for g in sys.argv[1:]:
        run(g)
        if g=='public':cluster()
