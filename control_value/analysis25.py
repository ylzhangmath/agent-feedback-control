"""Predeclared analysis plus descriptive projection/collision audits."""
from itertools import combinations
from predict25 import *
from bounds25 import bounds,expand
from sample25 import run

def summarize(tables,xs,d,certs):
    q=utility(d)
    diff=q[:,:,1:]-q[:,:,:1]
    a1=diff[:,:6].mean(1)
    a2=diff[:,6:].mean(1)
    sel=np.array([[select(x) for x in seq] for seq in (a1,a2)])
    action=np.array([[ARMS.index(c) if c in ARMS else 0 for c in line] for line in sel])
    # Swapping selector and evaluator preserves independence within each pair.
    row=np.arange(len(xs))
    average=np.stack((q[:,:6].mean(1),q[:,6:].mean(1)))
    def half_gain(k,l):
        return average[l,row,action[k]]-average[l,:,0]
    cross=(half_gain(0,1)+half_gain(1,0))/2
    same=(half_gain(0,0)+half_gain(1,1))/2
    for i,x in enumerate(xs):
        z=certs[i]
        assert z['root']==x['root']
        record=dict(root=x['root'],first=sel[0,i],second=sel[1,i],self_gain=same[i],split_gain=cross[i])
        for k,arm in enumerate(ARMS):
            record[arm]=q[i,:,k].mean()
            record[arm+'_pass']=d[i,:,k,0].sum()
        record['W_paid']=d[i,:,2,1].sum()
        for k,arm in enumerate(['IC','WC']):
            record[arm]=diff[i,:,k].mean()
            record[arm+'_first']=a1[i,k]
            record[arm+'_second']=a2[i,k]
        tables['estimates'].append(packed(**record))
    for cohort in [*ANCHORS,'distinct']:
        ix=np.flatnonzero([x[cohort] if cohort!='distinct' else True for x in xs])
        verdict=np.array([certs[i]['verdict'] for i in ix])
        for axis in ['all','kind','cap','slack','need']:
            level=np.array([('all' if axis=='all' else
               ('0' if x[axis]==0 else '1-3' if x[axis]<=3 else '4+') if axis=='slack' else
               ('1' if x[axis]==1 else '2-3' if x[axis]<=3 else '4-6' if x[axis]<=6 else '7+') if axis=='need'
               else str(x[axis])) for i in ix for x in [xs[i]]])
            for key in sorted(set(level)):
                ids=ix[level==key]
                v=verdict[level==key]
                item=dict(group=cohort,axis=axis,level=key,n=len(ids),
                       tasks=len(set(xs[i]['task'] for i in ids)),
                       exact=sum(certs[i]['exact'] for i in ids),
                       **{a:sum(v==a) for a in ('I','W','C','U')},
                       positive=sum(certs[i]['positive'] for i in ids),
                       part=sum(certs[i]['positive'] and certs[i]['verdict']=='U' for i in ids),
                       agree=np.mean(sel[0,ids]==sel[1,ids]),self_gain=same[ids].mean(),
                       split_gain=cross[ids].mean(),wait_paid=d[ids,:,2,1].mean())
                for k,arm in enumerate(ARMS):
                    item[arm+'_rate']=d[ids,:,k,0].mean()
                for code,k,l in [('IC',1,0),('WC',2,0),('IW',1,2)]:
                    item[code]=(q[ids,:,k]-q[ids,:,l]).mean()
                    item[code+'_lo']=np.mean([certs[i][code+'_lo'] for i in ids])
                    item[code+'_hi']=np.mean([certs[i][code+'_hi'] for i in ids])
                tables['identification'].append(packed(**item))
        for j,target in enumerate(('IC','WC')):
            a,b=a1[ix,j],a2[ix,j]
            corr=np.corrcoef(a,b)[0,1] if a.std()>0 and b.std()>0 else ''
            tables['noise'].append(packed(group=cohort,target=target,n=len(ix),
                  correlation=corr,mae=abs(a-b).mean(),sd_means=diff[ix,:,j].mean(1).std(ddof=1),
                  sampling_rms=np.sqrt(diff[ix,:,j].var(1,ddof=1).mean()/REPS),
                  changed_side=np.mean((a>.01)!=(b>.01))))


def collisions(tables,xs,certs):
    # Description only. No aggregation of incompatible continuations into a policy.
    for label,cols in [('simple',columns('simple')),('room',columns('room')),
                       ('actor',columns('actor')),('full',columns('full'))]:
        groups=defaultdict(list)
        for i,x in enumerate(xs):
            groups[tuple(x[k] for k in cols)].append(i)
        pairs=disjoint=0
        for members in groups.values():
            for i,j in combinations(members,2):
                if xs[i]['task']==xs[j]['task']:
                    continue
                pairs+=1
                def possible(k):
                    z=certs[k]
                    best=max(z[a+'_lo'] for a in ARMS)
                    return {a for a in ARMS if z[a+'_hi']+.01>=best}
                diff=not possible(i)&possible(j)
                disjoint+=int(diff)
                tables['pairs'].append(dict(projection=label,a=xs[i]['root'],b=xs[j]['root'],
                  allowable_a=''.join(sorted(possible(i))),allowable_b=''.join(sorted(possible(j))),
                  disjoint=int(diff)))
        tables['collisions'].append(dict(model=label,states=len(groups),pairs=pairs,conflicts=disjoint))


def value_audit(tables,xs,certs):
    """Descriptive transport of already selected actions through the computation intervals."""
    bykey={(v['root'],v['model'],v['scheme']):v['action'] for v in tables['oof']}
    oracle={}
    for f,b in zip(xs,certs):
        assert f['root']==b['root']
        oracle[f['root']]=b
    for anchor in ANCHORS:
        eligible=[x for x in xs if x[anchor]]
        for scheme in ('fold','kind'):
            for model in POLICY:
                comparisons=[]
                for x in eligible:
                    k=x['root']
                    z=oracle[k]
                    c=(bykey[k,model,scheme] if model in MODELS else actions(model,[x],{})[0])
                    action='C' if c=='U' else c
                    extra=.00002 if model in MODELS or model=='risk_rule' else 0.
                    lo,hi=(0.,0.) if action=='C' else (z[action+'C_lo'],z[action+'C_hi'])
                    gap=max([0.]+[z[a+'_lo']-z[action+'_hi'] for a in ARMS if a!=action])
                    possible=max([0.]+[z[a+'_hi']-z[action+'_lo'] for a in ARMS if a!=action])
                    comparisons.append([lo-extra,hi-extra,gap,possible,int(gap>.01),int(possible<=.01)])
                lo,hi,gap,possible,dominated,within=np.array(comparisons).T
                tables['policy_bounds'].append(packed(group=anchor,scheme=scheme,model=model,n=len(eligible),
                    gain_lo=lo.mean(),gain_hi=hi.mean(),regret_lo=gap.mean(),regret_hi=possible.mean(),
                    dominated=int(dominated.sum()),within=int(within.sum())))


def main(path=OUT):
    xs=features()
    table=defaultdict(list)
    table['prefix']=xs
    cache=bank(('sample',))
    rows=run(cache)
    assert rows==list(r.compressed(DATA/'rollouts.jsonl.gz'))
    qs,full=expand()
    if qs:
        table['queries']=qs
    certs=bounds(full)
    table['bounds']=certs
    d=sample_arrays(xs,rows)
    summarize(table,xs,d,certs)
    collisions(table,xs,certs)
    evaluate(table,xs,d)
    value_audit(table,xs,certs)
    stages=Counter(z['reason'] for z in rows)
    table['inventory'].append(dict(points=len(xs),tasks=len(set(x['task'] for x in xs)),
          trials=len(rows),steps=sum(len(z['actions']) for z in rows),**stages,
          source=len(bank(())),new_sample=sum(1 for _ in read('sample')),new_bounds=sum(1 for _ in read('bounds')),
          tokens=sum(z[2] for k in ['sample','bounds'] for z in read(k))))
    r.OUT=path
    for key,items in table.items():
        if items:
            r.table(key,items)
    print(table['inventory'])


if __name__=='__main__':
    main()
