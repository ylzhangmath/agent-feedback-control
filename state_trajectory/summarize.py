"""Compute equal-domain paired losses and task-cluster intervals for fixed held-out forecasts."""
from fit import *
def strata(d,full):
    yield 'all',np.ones(len(d['y']),bool)
    for k in ('kind','phase','budget'):
        for v in np.unique(d[k]):
            yield k+'/'+str(v),d[k]==v
    for a,b in ((10,30),(40,60),(70,90)):
        yield 'steps/'+str(a)+'-'+str(b),(d['step']>=a)&(d['step']<=b)
    if full:
        for k in np.unique(d['kind']):
            for phase in np.unique(d['phase']):
                yield 'cell/'+k+'/'+phase,(d['kind']==k)&(d['phase']==phase)
        yield 'without_deadline',d['step']+10<d['budget']
        yield 'no_short_window',d['end']==0
        yield 'nonnegative',d['neg']==0
        yield 'after_10',d['step']>10
        yield 'last_slot',d['step']+10==d['budget']
        yield 'before_100',d['step']<90
        for t in np.unique(d['step']):yield 'step/'+str(t),d['step']==t
        if np.any(np.char.startswith(d['task'],'TWXSimon')):
            yield 'without_simon',~np.char.startswith(d['task'],'TWXSimon')
def task_table(d,ix,loss):
    # Each task bar is an equal average over runs that have at least one window here.
    ids,rev=np.unique(d['_task'][ix],return_inverse=True)
    rid=d['_rid'][ix];base=1/np.bincount(rid)[rid]
    w=base/np.bincount(rev,base)[rev]
    m=np.array([np.bincount(rev,w*loss[ix,i]) for i in range(loss.shape[1])]).T
    bytask=d['_kind'][np.unique(d['_task'],return_index=True)[1]][ids]
    return m,bytask,ids
def boot(kind):
    # stratified paired bootstrap, conditional on the already fitted predictions
    r=np.random.default_rng(71027)
    L=len(np.unique(kind))
    w=np.zeros((4000,len(kind)))
    for f in np.unique(kind):
        loc=np.flatnonzero(kind==f);n=len(loc)
        w[:,loc]=r.multinomial(n,np.full(n,1/n),4000)/(L*n)
    return w
def estimate(group,mode='task',target='y',file=None):
    d=load(group)
    pred=dict(np.load(file if file else OUT/(group+'_'+mode+'_'+target+'.npz')))
    ff=pred.pop('folds');names=list(pred)
    y=d[target]
    details=[];overall=[];bytask=[]
    comparisons=[('main','S',FULL)]
    if 'SR' in pred:
        comparisons.extend([(g,'S'+GR.replace(g,''),FULL) for g in GR])
        comparisons.extend([('exclude_'+g,'no'+g,'best') for g in GR])
        comparisons.extend([('add_'+k,'S',k) for k in ['SR','SG','SF','SP','two','six','memory','long','best','cheap','shuffled','short','noise']])
        comparisons.extend([('loss_'+k,k,FULL) for k in ['memory','shuffled','short','six','two','cheap','best']])
        comparisons.extend([(k,k,k+'_L') for k in ['weak','strong','fine','unscored','thin'] if k in pred])
        comparisons.append(('older_than_10',FULL,'long'))
    loss=np.column_stack([(v-y)**2 for v in pred.values()]+[y])
    keep='SR' in pred
    for section,subset in strata(d,keep):
        ix=np.flatnonzero(subset)
        if not len(ix):continue
        vals,fam,ids=task_table(d,ix,loss)
        w=1/np.bincount(fam)[fam];w=w/w.sum()
        avg=w@vals
        counts=dict(group=group,split=mode,target=target,section=section,tasks=len(ids),
                    runs=len(np.unique(d['_rid'][ix])),windows=len(ix),positive=int(y[ix].sum()),rate=avg[-1])
        if section=='all':
            for key,row in zip(ids,vals):
                j=np.argmax(d['_task']==key)
                bytask.append(dict(task=d['task'][j],kind=d['kind'][j],**dict(zip(names+['rate'],row))))
        for j,name in enumerate(names):
            overall.append(dict(**counts,model=name,brier=avg[j],vs_S=avg[names.index('S')]-avg[j]))
        vals=vals[:,:-1]
        b=boot(fam)
        pre=np.array([names.index(a) for _,a,_ in comparisons])
        post=np.array([names.index(c) for _,_,c in comparisons])
        dif=vals[:,pre]-vals[:,post]
        lo,hi=np.quantile(b@dif,[.025,.975],axis=0)
        for j,(key,a,c) in enumerate(comparisons):
            delta=avg[pre[j]]-avg[post[j]]
            tag='uncertain'
            if len(ids)<10 or min(counts['positive'],len(ix)-counts['positive'])<10:tag='sparse'
            elif lo[j]>.01:tag='above'
            elif hi[j]<.01:tag='below'
            details.append(dict(**counts,contrast=key,left=a,right=c,brier_left=avg[pre[j]],brier_right=avg[post[j]],
                                delta=delta,lo=lo[j],hi=hi[j],better=int(np.sum(dif[:,j]>0)),bound=tag))
    return overall,details,bytask
def summarize(group):
    allrows=[];allcomparisons=[]
    for mode,y in [('task','y')]+([('family','y'),('agent','y') if group=='public' else ('task','new')] if group!='pilot' else []):
        scores,stats,table=estimate(group,mode,y)
        write(OUT/(group+'_'+mode+'_'+y+'_tasks.csv'),table)
        allrows+=scores;allcomparisons+=stats
    write(OUT/(group+'_metrics.csv'),allrows)
    write(OUT/(group+'_contrasts.csv'),allcomparisons)
    for r in allcomparisons:
        if r['contrast']=='main' and (r['section']=='all' or (r['split']=='task' and r['target']=='y' and r['section'].split('/')[0] in ('kind','phase','steps','budget'))):
            print(r['split'],r['target'],r['section'],r['tasks'],r['windows'],*[round(r[x],5) for x in ('rate','brier_left','brier_right','delta','lo','hi')])
if __name__=='__main__':
    for group in sys.argv[1:]:summarize(group)
