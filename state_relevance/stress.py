"""Sensitivity analyses. Match coverage inside each domain, and compare future reuse separately."""
import numpy as np
import common as c
import assess


def matched(rows):
    results,intervals=[],[]
    for group,rs in list(assess.slices(rows))[:4]:
        y=[r['expert'] for r in rs]
        gate=[r['gate'] for r in rs]
        w,idx=assess.weights(rs)
        base=assess.dist(y,gate,w,idx)
        for split in ('question','domain'):
            for method in ('K','full'):
                preds={}
                for domain,sub in c.groups(rs,'domain'):
                    size=sum(r['gate']!='U' for r in sub)
                    p=assess.rank(sub,split+'_'+method,size)
                    assert len(p)-p.count('U')==size
                    preds.update({(r['rid'],r['pos']):q for r,q in zip(sub,p)})
                p=[preds[r['rid'],r['pos']] for r in rs]
                tag=dict(subset=group,split=split,method=method)
                results.append(dict(**tag,**assess.stats(assess.cmatrix(y,p))))
                test=assess.dist(y,p,w,idx)
                intervals.append(assess.interval(dict(**tag,clusters=w.shape[1]),'gate_minus_rank',
                                                   base['risk']-test['risk']))
    c.table('within_domain',results)
    c.table('within_intervals',intervals)
    detail=[]
    for group,rs in assess.slices(rows):
        for method in ['gate','gate_open','domain_full']:
            for p,sub in c.groups(rs,method):
                useful=sum(r['expert']=='P' for r in sub)
                witness=sum(r['witness'] for r in sub)
                detail.append(dict(subset=group,method=method,output=p,n=len(sub),
                    templates=len({r['task'] for r in sub}),expert_positive=useful,witness=witness,
                    fraction=c.frac(witness,len(sub)),effect_seen=sum(r['effect_seen'] for r in sub),
                    closed=sum(r['closed'] for r in sub)))
    c.table('use_witness',detail)
    positives=[]
    for group,rs in list(assess.slices(rows))+[('long_fresh',[r for r in rows if r['fresh'] and r['n']>=20])]:
        w,idx=assess.weights(rs)
        y=[r['expert'] for r in rs]
        for policy in ['fresh_only','fresh_link','any_link','fresh_link_open']:
            def accept(r):
                if policy=='fresh_only':
                    return r['fresh']
                if policy=='any_link':
                    return r['gate']=='P'
                return r['fresh'] and r['gate_open' if policy=='fresh_link_open' else 'gate']=='P'
            p=['P' if accept(r) else 'U' for r in rs]
            sub=[r for r in rs if accept(r)]
            vals=assess.dist(y,p,w,idx)['P_precision']
            inter=assess.interval({},'precision',vals)
            positives.append(dict(subset=group,policy=policy,n=len(rs),issued=len(sub),
                coverage=c.frac(len(sub),len(rs)),clusters=len({r['task'] for r in sub}),
                hit=sum(r['expert']=='P' for r in sub),neutral=sum(r['expert']=='N' for r in sub),
                error=sum(r['expert']=='X' for r in sub),witness=sum(r['witness'] for r in sub),
                precision=inter['value'],lo=inter['lo'],hi=inter['hi'],replicates=inter['replicates']))
    c.table('positive',positives)
    # How much of the hit rate comes from choosing easier domains?
    standardized=[]
    for tag in ['all','20+']:
        pool=[r for r in rows if r['fresh'] and (tag=='all' or r['n']>=20)]
        weights,idx=assess.weights(pool)
        for grouping in ['domain','domain_length']:
            buckets={}
            for i,r in enumerate(pool):
                k=(r['domain'],r['n']>=20 if grouping=='domain_length' else None)
                buckets.setdefault(k,[]).append(i)
            n,valid,expected=np.zeros((3,len(weights)))
            for ids in buckets.values():
                mat=np.zeros((weights.shape[1],4),int)
                for j in ids:
                    g=pool[j]['gate']=='P'
                    y=pool[j]['expert']=='P'
                    mat[idx[j]]+=[1,g,y,g and y]
                total,issued,positive,hit=(weights@mat).T
                n+=issued
                valid+=hit
                expected+=issued*positive/np.maximum(total,1)
            diff=np.divide(valid-expected,n,out=np.full(len(n),np.nan),where=n>0)
            inter=assess.interval({},'gap',diff)
            standardized.append(dict(subset=tag,matched=grouping,n=int(n[0]),hit=int(valid[0]),
                precision=c.frac(valid[0],n[0]),expected_precision=c.frac(expected[0],n[0]),
                gap=inter['value'],lo=inter['lo'],hi=inter['hi'],replicates=inter['replicates']))
    c.table('standardized',standardized)


def world():
    # Reweight game/seed clusters, not individual views. Estimate only observed association.
    out=[]
    for name,rs in [('all',list(c.read('locations')))]+c.groups(list(c.read('locations')),'split'):
        groups=c.groups(rs,'task')
        m=len(groups)
        w=np.random.default_rng(170017).multinomial(m,np.full(m,1/m),1000)
        w=np.vstack((np.ones(m,int),w))
        v={}
        for kind in ['fills','alternative','known_target']:
            events=[[e for r in g for e in r['events'] if e['kind']==kind] for _,g in groups]
            totals=w@np.array([len(g) for g in events])
            for col in ['pick','placed']:
                hits=w@np.array([sum(bool(e[col]) for e in g) for g in events])
                v[kind,col]=np.divide(hits,totals,out=np.full(len(totals),np.nan),where=totals>0)
                out.append(assess.interval(dict(subset=name,clusters=m,kind=kind,against=''),
                           col,v[kind,col]))
        for alt in ['alternative','known_target']:
            for col in ['pick','placed']:
                out.append(assess.interval(dict(subset=name,clusters=m,kind='fills',against=alt),
                           col,v['fills',col]-v[alt,col]))
    c.table('world_intervals',out)
    repeats=[]
    for r in c.read('locations'):
        for prev,e in zip(r['events'],r['events'][1:]):
            if prev['step']+1==e['step'] and prev['reply']==e['reply']:
                assert not e['gain']
                repeats.append(dict(rid=r['rid'],step=e['step'],kind=e['kind'],pick=e['pick'],placed=e['placed']))
    c.table('repeat_views',repeats)


if __name__=='__main__':
    import csv
    with (c.OUT/'predictions.csv').open() as f:
        rows=list(csv.DictReader(f))
    for r in rows:
        for k in ['pos','witness','effect_seen','closed','fresh','n']:
            r[k]=int(r[k])
        for k in list(r):
            if k.endswith('_rank'):
                r[k]=float(r[k])
    matched(rows)
    world()
