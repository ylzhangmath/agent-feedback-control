"""C transport and incremental runtime. Only packets already delivered can repair a prefix."""
from time import perf_counter_ns as ns
from transfer import *


def bench(time,p,profile,ticks):
    ticks=np.array(ticks)
    time.append(packed(part=p,channel=profile,points=len(ticks),observation_us95=np.quantile(ticks[:,0],.95),
                   read_us95=np.quantile(ticks[:,1],.95),total_us95=np.quantile(ticks[:,:2].sum(1),.95),
                   max_cache_bytes=ticks[:,2].max(),max_packet_bytes=ticks[:,3].max()))


def pressure(d,models,results,tables,time):
    f=r.feed
    runs=new.replay('C')
    mask=d.meta['role']==1
    starts=dict(zip(d.meta['rid'],np.cumsum(d.sizes)-d.sizes))
    for name in ['ordered','shuffled','delay','loss','mixed']:
        known=np.zeros(len(d.x),bool)
        history=known.copy()
        worlds=np.zeros(len(d.x),int)
        ticks=[]
        for run in runs:
            t,es=run[-1]
            log=[]
            offset=starts[run[2]]
            gold=local_series(run)
            for k,((start,_),packets) in enumerate(zip(f.checkpoints(t,es),f.flight(t,es,name),strict=True),1):
                i=offset+k-1
                a=ns()
                inp=f.visible(start,t['permit'],k,packets,arrival=True)
                rows=sorted(inp.rows,key=lambda v:(v[0].k,'UBPA'.index(v[0].typ)))
                # Late receipts can repair earlier exact sets in the active anchor block only.
                for block in range(rows[0][0].k,k+1):
                    slice_=tuple(v for v in rows if v[0].k<=block)
                    z,info=streams.missing.infer(inp._replace(rows=slice_,k=block))
                    op,idx=slice_[-1][0].arg
                    value=None if z['M1']==m.U else set(z['M1'])
                    item=(value,(op,idx),0 if op in ('write','set','reopen') else 1 if op in ('consult','inspect') else 2,[])
                    if block==k:
                        log.append(item)
                    else:
                        log[block-1]=item
                worlds[i]=info['worlds']
                known[i]=value is not None
                # Conservative. No imputation after loss of earlier peak or gain.
                history[i]=all(v[0] is not None for v in log)
                b=ns()
                layer='history' if history[i] else 'simple' if known[i] else 'time'
                x=[run[3]-k,k/run[3],run[3]]
                if history[i]:
                    x=list(prefix(log,8,run[3]))[-1]
                elif known[i]:
                    x.extend([len(value)/8,(len(value)/8)**2])
                for bank in models:
                    fit=bank[d.fold[d.run[i]]].get(layer)
                    if fit:
                        score(fit[0],np.array(x,np.float32))
                c=ns()
                ticks.append(((b-a)/1000,(c-b)/1000,
                     len(m.pack([(sorted(z) if z is not None else None,act,j) for z,act,j,_ in log]).encode()),
                     len(repr(inp).encode())))
                assert value is None or value==gold[k-1][0]
                assert np.array_equal(np.asarray(x,np.float32),d.x[i,:len(x)])
        bench(time,'C',name,ticks)
        for j,outputs in enumerate(results):
            ii=d.rows(mask,j)
            y=d.y[ii,j]>0
            b,s,h=(outputs['retrain',key][0,ii] for key in ('time','simple','history'))
            keep=history[ii]
            back=np.where(known[ii],s,b)
            route=np.where(keep,h,back)
            if name in ('ordered','shuffled'):
                assert keep.all()
            tables['transport'].append(packed(profile=name,target=TARGETS[j],n=len(y),
               worlds_max=worlds[ii].max(),current=avg(known[ii]),history=avg(keep),
               full=avg((h-y)**2),served=avg((h[keep]-y[keep])**2),same_simple=avg((s[keep]-y[keep])**2),
               base_route=avg((back-y)**2),fallback=avg((route-y)**2),served_all=avg(np.isfinite(route))))


def cost(p,d,banks,time):
    ticks=[]
    for fold in banks[0]:
        runs=(d.fold==fold)&(d.meta['role']>0)
        ids=np.flatnonzero(runs[d.run])
        # Sample all stages. Benchmark readout alone after state estimation.
        for i in ids[::max(1,len(ids)//1000)]:
            x=d.x[i,:15]
            a=ns()
            for bank in banks:
                fit=bank[fold].get('history')
                if fit:
                    score(fit[0],x)
            elapsed=ns()-a
            # Packed representation: current vector, 10x(act,receipt,5 numbers), prev + peak, two cooldowns.
            ticks.append((0,elapsed/1000,x.nbytes+10*(2*4+5*4)+3*4+2*4,0))
    bench(time,p,'read_only',ticks)
