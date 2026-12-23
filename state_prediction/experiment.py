"""Frozen evaluation. Writes reproducible paired task and point-level results."""
from collections import Counter,defaultdict
from itertools import chain
from time import monotonic
import sys
import numpy as np
from live import OUT,REPO,r,m
from streams import replay,old,public_iter,locals_iter,PUBLIC
from design import Matrix,CORE,EXTRA,MEM
from risk import predict,measure,KEYS,MAJOR,rnd,pairs

NAMES='A B C M O S X xA xB xC'.split()


def partition_effects(d,ix,models,label,part,actors):
    """Descriptive strata of existing forecasts only. Never enter training."""
    available=set(['simple','full','hist','no_D05','no_D06','no_action','no_repeat','no_movement'])
    y=d.y[label]
    comparisons=[(a,b) for a,b in pairs(models) if a in available and b in available]
    groups=[]
    if actors:
        by_agent=defaultdict(list)
        for i in ix:
            by_agent[actors[d.meta['rid'][i]]].append(i)
        groups.extend(('actor',name,np.array(rows)) for name,rows in sorted(by_agent.items()))
    first=np.unique(d.run[ix],return_index=True)[1]
    groups.append(('first','all',ix[first]))
    for view,name,ids in groups:
        w=d.weight(ids)
        loss={k:w@((models[k][ids]-y[ids])**2) for k in available if k in models}
        for a,b in comparisons:
            yield dict(part=part,target=label,view=view,name=name,base=a,rich=b,n=len(ids),
                   runs=len(set(d.run[ids])),groups=len(set(d.cluster[ids])),delta=rnd(loss[a]-loss[b]))


def evaluate(part,items):
    tick=monotonic()
    d=Matrix(items)
    print(part,'matrix',len(d.run),round(monotonic()-tick,2),flush=True)
    tables=defaultdict(list)
    by_cluster=[]
    local=[]
    transferred=part.startswith('x')
    public=part in ('S','X','O')
    actors={}
    if public:
        actors={z['rid']:z['agent'] for z in
            r.compressed(REPO/'state_trajectory/data'/(PUBLIC[part]+'.jsonl.gz'))}
    for label in list(KEYS)+[v for v in d.y if v not in KEYS]:
        if transferred and label not in KEYS:
            continue
        result=predict(d,label,transferred)
        base=dict(part=part,target=label)
        if result is None:
            tables['excluded'].append(dict(**base,reason='no_test_or_train_risk_set'))
            continue
        ix,models,audit=result
        if label in KEYS and not transferred:
            tables['strata'].extend(partition_effects(d,ix,models,label,part,actors))
        for z in audit:
            tables['fit'].append(dict(**base,**z))
        slices=[('all',ix)]
        if label in KEYS and not transferred:
            for j,name in enumerate(('early','middle','late')):
                slices.append((name,ix[d.phases[ix]==j]))
            if not public:
                for name in sorted(set(d.meta['d'][ix])):
                    slices.append((str(name),ix[d.meta['d'][ix]==name]))
            if part in ('C','M'):
                # C receives joint flags only after predictions. Same risk-set rows as M.
                slices.extend([('joint',ix[d.meta['joint'][ix]==1]),('other',ix[d.meta['joint'][ix]==0])])
        for view,ids in slices:
            if len(ids)==0:
                continue
            preds=models if view=='all' else {k:v for k,v in models.items() if k in MAJOR}
            results,cal,cluster,effects=measure(d,label,ids,preds,part+label+view)
            for name,rows in [('risk',results),('effects',effects)]:
                tables[name].extend(dict(**base,view=view,**z) for z in rows)
            if view=='all':
                tables['calibration'].extend(dict(**base,**z) for z in cal)
                by_cluster.extend(dict(**base,**z) for z in cluster)
        if label in KEYS and not public:
            for i in ix:
                local.append(dict(**base,rid=str(d.meta['rid'][i]),k=int(d.meta['k'][i]),
                                y=int(d.y[label][i]),joint=int(d.meta['joint'][i]),
                                **{k:rnd(v[i]) for k,v in models.items() if k in MAJOR}))
        if label=='P10':
            print(part,'P10 fit',round(monotonic()-tick,2),flush=True)
    idx=np.where(d.meta['split']!=0)[0]
    for block in ['clock','progress',*CORE,*EXTRA,*MEM,'order','detail']:
        if block not in d.x:
            continue
        x=d.x[block][idx]
        tables['features'].append(dict(part=part,block=block,width=x.shape[1],
              changing=int((np.ptp(x,axis=0)>0).sum()),float32_bytes=4*x.shape[1]))
    tables['samples'].append(dict(part=part,train_only=int((d.meta['split']==0).sum()),
        n=len(idx),runs=len(set(d.run[idx])),groups=len(set(d.cluster[idx])),
        joint=int(d.meta['joint'][idx].sum())))
    print(part,'done',round(monotonic()-tick,2),flush=True)
    return tables,by_cluster,local


def dataset(part,training,tests,common):
    if part in ('S','X','O'):
        yield from public_iter(part)
        return
    transfer=part.startswith('x')
    masked=part=='M'
    p='C' if masked else part[-1]
    train=[x for x in training if (x[0]==p)!=transfer]
    for new,run in chain(((False,t) for t in train),((True,t) for t in tests[p])):
        for h,y,z,i,n in locals_iter(run,new,masked):
            if new and part=='M':
                common[h['rid'],i]=h['joint']
            if new and part=='C':
                h['joint']=common[h['rid'],i]
            yield h,y,z,i,n


def coherence(points):
    # Post-hoc consistency audit of separately fitted, mutually exclusive events.
    px={(v['part'],v['rid'],v['k']):v for v in points if v['target']=='P10'}
    samples=defaultdict(list)
    for z in points:
        if z['target']!='R10':
            continue
        other=px[z['part'],z['rid'],z['k']]
        assert z['y']+other['y']<=1
        for name in MAJOR:
            if name in z:
                samples[z['part'],name].append(z[name]+other[name])
    for (part,model),v in sorted(samples.items()):
        q=np.asarray(v)
        yield dict(part=part,model=model,n=len(q),over=int((q>1.000001).sum()),
              over05=int((q>1.05).sum()),maximum=rnd(q.max()),mean_excess=rnd(np.maximum(q-1,0).mean()))


def run(folder=OUT,parts=None):
    r.OUT=folder
    parts=parts or NAMES
    order=[x for x in ['M','C','B','A','xA','xB','xC','O','S','X'] if x in parts]
    training=[]
    tests={}
    if any(p not in ('S','O','X') for p in order):
        training=list(old())
        assert len(training)==208
        for p in 'ABC':
            if p in parts or 'x'+p in parts or (p=='C' and 'M' in parts):
                tests[p]=list(replay(p))
                assert len(tests[p])==(24 if p=='A' else 32)
    common={}
    tables=defaultdict(list)
    clusters=[]
    points=[]
    for part in order:
        result,cur,z=evaluate(part,dataset(part,training,tests,common))
        clusters.extend(cur)
        points.extend(z)
        for name,rows in result.items():
            tables[name].extend(rows)
    for name,rows in tables.items():
        if rows:
            r.table(name,rows)
    r.save(folder/'clusters.jsonl.gz',clusters)
    r.save(folder/'points.jsonl.gz',points)
    if tests:
        r.table('coherence',coherence(points))
        log=[]
        for p,rs in tests.items():
            for record in rs:
                group,d,rid,cap,g,n,q,batch,_=record
                log.append(dict(part=p,domain=d,rid=rid,limit=cap,actions=len(batch),n=len(n),
                           terminal_pass=int(len(batch[-1][1])==len(n))))
        r.table('new_runs',log)


if __name__=='__main__':
    run()
