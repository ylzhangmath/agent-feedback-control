"""Replay the online path one call at a time and check it against the batch predictions."""
from time import perf_counter_ns as ns
from collections import defaultdict
import numpy as np
import source22 as new
from source22 import r,m,events,OUT,ROOT,prev,prior
from scores import fit,score,support
from warning import Risk,dataset,FULL,available,joint_fit
from observe import update
from events import design
from joint20 import distribution


def params(p,stages):
    d=events.Dataset(p,(v for run in stages[0] for v in events.local(run,p,0)))
    x=np.column_stack([d.x[k] for k in events.BLOCKS['joint']]).astype(float)
    use=np.ptp(x,axis=0)>0
    w=d.weight(np.arange(len(x)))
    a=x[:,use]
    mu=w@a
    sd=np.maximum(.05,np.sqrt(w@((a-mu)**2)))
    a=np.column_stack([np.ones(len(a)),np.clip((a-mu)/sd,-6,6)])
    coef,_=joint_fit(a,d.mask,d.code,w)
    return use,mu,sd,coef


def joint(par,p,z,k,cap,kind,n):
    if len(z['M1'])==n or k==cap:
        return [0.]*9
    use,mu,sd,coef=par
    step=design.encode(dict(k=k,cap=cap,d=kind),z,n,[])
    x=np.asarray([v for key in events.BLOCKS['joint'] for v in step[key]],np.float32)[use]
    logits=coef[0]+np.clip((x-mu)/sd,-6,6)@coef[1:]
    mask=events.allowed(p,cap-k,*events.limits(p,z,n))
    return [1.,*(distribution(logits[None,:],mask[None,:])[0]@events.READ)]


def run(parts='ABC',out=ROOT,archive=OUT):
    r.OUT=out
    ref={(z['rid'],z['k'],z['e']):z['scores']['joint'] for z in r.compressed(archive/'scores.jsonl.gz')}
    thresholds={(z['part'],z['event']):z['cut'] for z in r.read(archive/'alerts.csv') if z['model']=='joint' and z['pct']=='90'}
    old,more,dev=events.archive()
    result=[]
    for p in parts:
        stages=[old[p]+more[p],dev[p],prior.replay(p),new.replay(p)]
        models={}
        par=params(p,stages)
        tr=dataset(p,stages)[0]
        for name in available(p):
            d=Risk(tr,name)
            if support(d.y,d.rid):
                models[name]=fit(d.x(FULL),d.y)
        stats=[]
        checked=0
        for _,kind,rid,cap,g,needs,permit,batch,_ in stages[-1]:
            state=m.initial(g,needs,cap,permit)
            cache=dict(passed=set(),gap=0,rep=[],past=[])
            cool=defaultdict(int)
            n=len(needs)
            for k,(e,_) in enumerate(batch,1):
                start=ns()
                z=m.step(state,e)
                clock=ns()
                f,rule,detect,ctx=update(state,cache,e,n,cap,z)
                prep=ns()
                f['trend']=joint(par,p,z,k,cap,kind,n)
                read=ns()
                vec=np.array([v for key in FULL for v in f[key]])
                vals={key:score(beta,vec) for key,beta in models.items()}
                for key,q in vals.items():
                    if k>cool[key] and (not detect[key] or key=='regress') and q>=float(thresholds[p,key]):
                        cool[key]=k+2
                end=ns()
                for key,q in vals.items():
                    value=ref.get((rid,k,key))
                    if value is not None:
                        assert abs(q-value)<1e-6,(p,rid,k,key,value,q)
                        checked+=1
                data={**cache,'passed':sorted(cache['passed']),'cool':dict(cool)}
                stats.append([(clock-start)/1000,(prep-clock)/1000,(read-prep)/1000,(end-read)/1000,
                              (end-clock)/1000,(end-start)/1000,len(m.pack(data).encode()),len(m.pack(state).encode())])
        assert checked==sum(v!='' for (rid,k,key),v in ref.items() if any(rid==x[2] for x in stages[-1]))
        for j,name in enumerate(['state_us','summary_us','joint_us','warnings_us','added_us','total_us','added_bytes','state_bytes']):
            x=np.array(stats)[:,j]
            result.append(dict(part=p,name=name,n=len(x),verified=checked,p50=round(np.median(x),3),
                           p95=round(np.quantile(x,.95),3),peak=round(x.max(),3),
                           model_bytes=sum(a.nbytes for a in par)+sum(v.nbytes for vs in models.values() for v in vs)))
        print(p,'stream predictions',checked,flush=True)
    r.table('timing',result)


if __name__=='__main__':
    run()
