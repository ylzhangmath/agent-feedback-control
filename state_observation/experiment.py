"""Run transport, checkpoint, budget and delay comparisons. All costs start after a trusted anchor."""
from policy import *
def sig(vals):
    return '/'.join(str(h.name())+'='+('?' if v is None else str(v)) for h,v in vals)
def ok(guess,y):return all(v==-1 or v==a for v,a in zip(guess,y))
def gap_info(K):
    return '|'.join(x.name() for x in K.gaps)
def sample():
    trace=[];costs=[];budgets=[];options=[];waits=[];prices=[];controls=[];witness={};bounds=[];stats=[]
    clock=time.monotonic()
    for t,es in logs():
        anchors={n:list(checkpoints(t,es,n)) for n in [3,6,12]}
        for profile in PROFILES:
            for k,((start,full),ps) in enumerate(zip(anchors[6],flight(t,es,profile)),1):
                entry=dict(key=t['key'],family=t['d'],profile=profile,k=k)
                y=full.y
                received=visible(start,t['permit'],k,ps)
                callbacks=visible(start,t['permit'],k,ps,arrival=True)
                chronological=play(received).y;arrival=play(callbacks).y
                begin=time.perf_counter_ns()
                K=Knowledge(received);u=K.certain(K.root);build=time.perf_counter_ns()-begin
                api=Archive(K,ps,full)
                assert ok(u,y) and tuple(v!=None for v in u)==K.app
                if not K.gaps:assert u==y
                unknown=K.ambiguous(K.root)
                delivered=[x for x in ps if x.delivery<=k]
                new=[x for x in ps if x.h.k==k]
                q=dict(entry,truth=symbols(y),direct=symbols(u),arrival=symbols(arrival),ordered=symbols(chronological),
                       gaps=gap_info(K),unseen=len(K.gaps),worlds=K.n,labels=len(set(K.y)),
                       permuted=int([h for h,v in received.rows if v!=None]!=[h for h,v in callbacks.rows if v!=None]),
                       late=sum(k<p.delivery<1000 for p in ps),lost=sum(p.delivery==1000 for p in ps),
                       headers=len(new),new_lost=sum(p.delivery==1000 for p in new),new_delay=sum(k<p.delivery<1000 for p in new),
                       cap=sum(p.capped for p in new))
                for j,axis in enumerate(AXES):
                    q['p'+axis]=K.pos[j].bit_count()/K.n if K.app[j] else ''
                    if u[j]!=-1:continue
                    tag=profile,axis
                    if tag not in witness:
                        pair=K.witness(j)
                        witness[tag]=dict(**entry,axis=axis,anchor=received.start._replace(cert=tuple(sorted(start.cert))),
                         visible=received.rows,gaps=gap_info(K),values=[K.values[h] for h in pair],outputs=[K.y[h] for h in pair])
                trace.append(q)
                s=Solver(K);begin=time.perf_counter_ns();worst,total,act=s.opt(K.root);solve=time.perf_counter_ns()-begin
                if profile=='mixed':stats.append(dict(gaps=len(K.gaps),worlds=K.n,build=build/1000,solve=solve/1000))
                nom=s.opt(K.root,True);static=s.static()
                assert worst<=static[0] and nom[1]<=total
                c=dict(entry,need=int(bool(unknown)),worlds=K.n,worst=worst,uniform_opt=nom[1]/K.n,
                    uniform_worst_tree=total/K.n,static=static[0],static_set='/'.join(static[1]),
                    fixed_bulk=5)
                for method in ('cheap','bulk','worst','mean'):
                    payment,path,r,_=s.execute(api,method)
                    assert r==y
                    if method=='worst':assert payment<=worst
                    c[method+'_spent']=payment;c[method+'_path']=path
                costs.append(c)
                if profile!='mixed':continue
                for j,axis in enumerate(AXES):
                    if y[j]==None:continue
                    sub=Solver(K,axes=1<<j);w,_,_=sub.opt(K.root)
                    spent,path,bits,_=sub.execute(api,'worst')
                    assert bits[j]==y[j] and spent<=w<=worst
                    options.append(dict(entry,axis=axis,need=int(u[j]==-1),worst=w,spent=spent,path=path))
                for b in range(6):
                    limited=s.limited(K.root,b)
                    for method in ('cheap','budget','worst'):
                        pay,path,answer,remain=s.execute(api,method,b)
                        assert pay<=b and ok(answer,y)
                        if b>=worst and method!='cheap':assert answer==y
                        budgets.append(dict(entry,method=method,budget=b,spent=pay,path=path,truth=symbols(y),after=symbols(answer),
                           need=int(bool(unknown)),robust=int(worst<=b),best_uniform_coverage=limited[0]/K.n))
                for key in PRICES:
                    price=s if key=='base' else Solver(K,key)
                    spent,path,r,_=price.execute(api,'worst');assert r==y
                    prices.append(dict(entry,tariff=key,need=int(bool(unknown)),worst=price.opt(K.root)[0],
                         paid=spent,first=path.split('/')[0] if path else '',static=price.static()[0]))
                for wait in (0,1,3):
                    # No frame with source time later than k can enter the estimator.
                    after=K if not wait else Knowledge(visible(start,t['permit'],k,ps,wait))
                    a=after.certain(after.root)
                    assert ok(a,y) and all(v in (-1,z) for v,z in zip(u,a))
                    policy=s if not wait else Solver(after);archive=api if not wait else Archive(after,ps,full)
                    pay,path,r,_=policy.execute(archive,'worst');assert r==y
                    wc=policy.opt(after.root)[0];assert wc<=worst
                    # Age is observable even when the eventual delivery time is not.
                    young=any(k-h.k<3 for h in K.gaps)
                    waits.append(dict(entry,wait=wait,initial=symbols(u),after=symbols(a),need=int(bool(unknown)),young=int(young),
                                   unresolved=len(after.gaps),spent=pay,worst=wc,path=path))
        # Keep the transport identical in the sensitivity test; truncate the *same* 12-round stream.
        packets=list(flight(t,es,'mixed',12))
        for span in (3,6,12):
            for k,((start,full),long_ps) in enumerate(zip(anchors[span],packets),1):
                ps=tuple(p for p in long_ps if p.h.k>((k-1)//span)*span)
                obs=visible(start,t['permit'],k,ps);K=Knowledge(obs);s=Solver(K);api=Archive(K,ps,full)
                a,path,y,_=s.execute(api,'worst');assert y==full.y==anchors[6][k-1][1].y
                controls.append(dict(key=t['key'],k=k,span=span,direct=int(not K.ambiguous(K.root)),worst=s.opt(K.root)[0],
                             paid=a,refresh=int(k>1 and (k-1)%span==0),capped=sum(x.capped for x in ps if x.h.k==k)))
        if t['key'].endswith('11'):print('done',t['key'],round(time.monotonic()-clock,1),flush=True)
    write(OUT/'trace.csv',trace);write(OUT/'payments.csv',costs);write(OUT/'budget_paths.csv',budgets)
    write(OUT/'axis_paths.csv',options);write(OUT/'wait_paths.csv',waits);write(OUT/'tariffs.csv',prices)
    write(OUT/'anchors.csv',controls)
    save(DATA/'witnesses.jsonl',witness.values());write(OUT/'timing.csv',stats)
    print('matrix',len(trace),'witnesses',len(witness))
if __name__=='__main__':verify();sample()
