"""Paired task-level comparisons. All confidence bands condition on fitted forecasts."""
from models import *
def strata(d,group):
    yield 'all',np.ones(len(d['y']),bool)
    for name in ['kind','phase','budget']:
        if name in d and len(np.unique(d[name]))>1:
            for v in np.unique(d[name]):yield name+'/'+str(v),d[name]==v
    for a,b in [(10,30),(40,60),(70,90)]:
        yield 'steps/'+str(a)+'-'+str(b),(d['step']>=a)&(d['step']<=b)
    valid=d['step']>10
    assert np.all((np.roll(d['rid'],1)==d['rid'])[valid])
    change=np.roll(d['phase'],1)!=d['phase']
    yield 'switch',change&valid
    yield 'same',(~change)&valid
    if group!='software':
        for k in np.unique(d['kind']):
            for p in np.unique(d['phase']):yield 'cell/'+k+'/'+p,(d['kind']==k)&(d['phase']==p)
    if group=='public':
        yield 'without_simon',~np.char.startswith(d['task'],'TWXSimon')
        yield 'full_window',d['end']==0
    if group=='executions':yield 'before_deadline',d['step']+10<d['budget']
def stats(kind,values):
    w=1/np.bincount(kind)[kind];w/=w.sum()
    avg=w@values
    b=boot(kind)@values
    return avg,b
def band(avg,b):
    """Symmetric max standardized deviation band over the 4 × 5 policies."""
    sd=np.maximum(b.std(0),1e-12)
    q=np.quantile(np.max(abs((b-avg)/sd),axis=1),.95)
    return avg-q*sd,avg+q*sd
def fields(d,sec,ix,ids):
    n=int(d['y'][ix].sum())
    return dict(section=sec,tasks=len(ids),runs=len(np.unique(d['rid'][ix])),windows=len(ix),positive=n,
         sparse=int(len(ids)<10 or min(n,len(ix)-n)<10))
def contrasts(group,d,q,versions=None,where=''):
    if versions is None:versions=['']
    names=list(q)
    loss=np.ascontiguousarray(np.column_stack([(q[k]-d['y'])**2 for k in names]),dtype=float)
    table=[];budgets=[];metrics=[];taskwise=[]
    for sec,sub in strata(d,group):
        ix=np.flatnonzero(sub)
        if len(ix)==0:continue
        m,family,ids=task_table(d,ix,loss)
        h=fields(d,sec,ix,ids)
        if sec=='all':
            for row,id_ in zip(m,ids):
                i=int(np.argmax(d['_task']==id_))
                taskwise.append(dict(task=d['task'][i],kind=d['kind'][i],**dict(zip(names,row))))
        avg,b=stats(family,m)
        point=dict(zip(names,avg))
        for k,v in point.items():metrics.append(dict(**h,model=k,brier=v))
        aux={};forms=[]
        def add(v,l,c,left,right):
            if left not in names or right not in names:return
            a=names.index(left);j=names.index(right)
            aux[v,l,c]=(avg[a]-avg[j],b[:,a]-b[:,j])
            forms.append((v,l,c,left,right,avg[a],avg[j]))
        for v in versions:
            pre=v+'_' if v else ''
            for l in levels(group):
                s=pre+l+'_'
                add(v,l,'D',s+'now',s+'past')
                add(v,l,'D_best',s+'now',s+'best')
                add(v,l,'D_available',s+'upk0',s+'upbest')
                add(v,l,'D_bridge',s+'now',s+'bridge')
                add(v,l,'RFP',s+'now',s+'path')
                if group!='software':add(v,l,'joint_ZG',s+'path',s+'past')
                add(v,l,'joint_RFP',s+'scores',s+'past')
                add(v,l,'exclude_ZG',s+'noZG',s+'best')
                for key in groups(group):
                    add(v,l,'only_'+key,s+'now',s+'only'+key)
                    add(v,l,'drop_'+key,s+'omit'+key,s+'past')
                    add(v,l,'exclude_'+key,s+'no'+key,s+'best')
                for key in ['one','three','five','age','rise','scores','trends']:
                    add(v,l,'loss_'+key,s+key,s+'past')
                for n in range(1,len(groups(group))):
                    add(v,l,'groups_'+str(n),s+'n'+str(n),s+'best')
                if l!='S0':
                    for a in ['now','past']:add(v,l,'better_'+a,pre+'S0_'+a,s+a)
            # use the same bootstrap draw on both sides of the interaction
            steps=[('S0','S3'),('S0','S1'),('S1','S2'),('S2','S3')]
            if group=='public':steps+=[('S1','words'),('words','S3')]
            for l,r in steps:
                for (vv,ll,c),(point0,bt) in list(aux.items()):
                    if vv!=v or ll!=l or (v,r,c) not in aux:continue
                    if not (c.startswith(('exclude_','only_','drop_')) or c in ('D','D_best','D_available','RFP','joint_ZG')):continue
                    point1,br=aux[v,r,c]
                    name=l+'-'+r
                    aux[v,name,c]=(point0-point1,bt-br)
                    forms.append((v,name,c,l,r,point0,point1))
        limits=np.quantile(np.column_stack([aux[v,l,c][1] for v,l,c,*_ in forms]),[.025,.975],axis=0)
        for i,(v,l,c,left,right,u,t) in enumerate(forms):
            table.append(dict(**h,method=v or 'ridge',level=l,contrast=c,left=left,right=right,
                         a=u,b=t,delta=u-t,lo=limits[0,i],hi=limits[1,i]))
        if not where:
            for mode in ['exact','available']:
                for ref in ['common','within']:
                    keys=[(l,k,l+'_'+('up' if mode=='available' else '')+'k'+str(k),
                           'common' if ref=='common' else l+'_'+('up' if mode=='available' else '')+'best') for l in LEVELS for k in K]
                    i0=[names.index(a) for _,_,a,_ in keys];i1=[names.index(a) for _,_,_,a in keys]
                    losses=avg[i0]-avg[i1];dist=b[:,i0]-b[:,i1]
                    lo,hi=np.quantile(dist,[.025,.975],axis=0)
                    low,high=band(losses,dist)
                    for i,(l,k,key,reference) in enumerate(keys):
                        budgets.append(dict(**h,mode=mode,reference=ref,level=l,k=k,brier=point[key],ref_brier=point[reference],loss=losses[i],lo=lo[i],hi=hi[i],sim_lo=low[i],sim_hi=high[i]))
    write(OUT/(group+where+'_contrasts.csv'),table)
    write(OUT/(group+where+'_risk.csv'),metrics)
    write(OUT/(group+where+'_tasks.csv'),taskwise)
    if budgets:write(OUT/(group+'_budgets.csv'),budgets)
    for row in table:
        if row['section']=='all' and row['contrast']=='D' and row['level'] in LEVELS+['S0-S3']:
            print(group,row['method'],row['level'],*[round(row[k],5) for k in ('a','b','delta','lo','hi')])
def summarize(group):
    d=base(group)
    q=dict(np.load(OUT/(group+'_pred.npz')));q.pop('folds')
    contrasts(group,d,q)
    if (OUT/(group+'_robust.npz')).exists():
        contrasts(group,d,dict(np.load(OUT/(group+'_robust.npz'))),['log','non'],'_robust')
if __name__=='__main__':
    for g in sys.argv[1:]:summarize(g)
