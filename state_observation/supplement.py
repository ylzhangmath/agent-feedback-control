"""Post-protocol diagnostics. No new agent or optimization of a delay penalty."""
from policy import *
def critical(K):
    # Is there any pair differing only here with a different diagnosis?
    for i,h in enumerate(K.gaps):
        stride=math.prod(len(x.options()) for x in K.gaps[i+1:])
        width=stride*len(h.options())
        if any(K.y[j]!=K.y[j-j%width+j%stride] for j in range(K.n)):
            yield h
def compare():
    detail=[];wait=[];examples={}
    for t,es in logs():
        for k,((start,full),ps) in enumerate(zip(checkpoints(t,es),flight(t,es,'mixed')),1):
            entry=dict(key=t['key'],k=k)
            K=Knowledge(visible(start,t['permit'],k,ps));api=Archive(K,ps,full)
            channels={
                'GLW':lambda name:name in ('G','L','W'),
                'GLW+A_now':lambda name:name in ('G','L','W','A'+str(k)),
                'no_U':lambda name:name[0] in 'PAB',
                'no_P':lambda name:name[0] in 'UAB',
                'no_A':lambda name:name[0] in 'UPB',
                'no_B':lambda name:name[0] in 'UPA',
                'receipts':lambda name:name[0] in 'UPAB',
            }
            for mode,allow in channels.items():
                ids=[i for i,n in enumerate(K.names) if allow(n)]
                # Channel ceiling experiment only. Give the selected fields in full, without pricing them.
                masks=defaultdict(int)
                for j,v in enumerate(K.values):
                    payload=v+tuple(next(x for x,mask in a.items() if mask&(1<<j)) for a in K.parts[len(v):])
                    masks[tuple(payload[i] for i in ids)]|=1<<j
                actual=masks[tuple(api.payload[i] for i in ids)]
                any_diff=0
                for s in masks.values():any_diff|=K.ambiguous(s)
                a=K.certain(actual)
                detail.append(dict(**entry,mode=mode,truth=symbols(full.y),after=symbols(a),unsafe=int(bool(any_diff)),
                                    **{'risk_'+x:int(bool(any_diff&(1<<i))) for i,x in enumerate(AXES)}))
                if mode=='GLW+A_now' and -1 in a:
                    for j,x in enumerate(AXES):
                        if a[j]!=-1 or x in examples:continue
                        other=next(i for i in range(K.n) if actual&(1<<i) and K.y[i][j]!=full.y[j])
                        examples[x]=dict(**entry,axis=x,gaps=[h.name() for h in K.gaps],
                            held={K.names[i]:api.payload[i] for i in ids},fills=[api.v,K.values[other]],labels=[full.y,K.y[other]])
            # Stop waiting when no still-deliverable individual field can change any diagnosis
            # across the current product of possible values. Never use delivery timestamps to decide.
            for age in range(4):
                available=K if not age else Knowledge(visible(start,t['permit'],k,ps,age))
                pivot=list(critical(available))
                assert bool(pivot)==bool(available.ambiguous(available.root))
                young=[h for h in pivot if k+age-h.k<3]
                diag=available.certain(available.root)
                solver=Solver(available)
                fee,path,y,_=solver.execute(Archive(available,ps,full),'worst')
                assert y==full.y
                for cap in (range(age,4) if not young else [age]):
                    wait.append(dict(**entry,cap=cap,ticks=age,critical='|'.join(h.name() for h in pivot),
                       could_arrive=len(young),after=symbols(diag),paid=fee,path=path,worst=solver.opt(available.root)[0]))
                if not young:break
    write(OUT/'ablation_paths.csv',detail)
    save(DATA/'snapshot_pairs.jsonl',examples.values())
    views=[]
    for mode in channels:
        z=[x for x in detail if x['mode']==mode]
        views.append(dict(mode=mode,possible=sum(x['unsafe'] for x in z),observed=sum('?' in x['after'] for x in z),
             **{a:sum(x['after'][i]=='?' for x in z) for i,a in enumerate(AXES)},
             **{'risk_'+a:sum(x['risk_'+a] for x in z) for a in AXES}))
    write(OUT/'ablations.csv',views)
    write(OUT/'early_paths.csv',wait)
    fixed={(x['key'],int(x['k']),int(x['wait'])):x for x in read('wait_paths')}
    times=[]
    for cap in range(4):
        z=[x for x in wait if x['cap']==cap]
        assert len(z)==1728
        for x in z:
            if cap!=2:assert x['after']==fixed[x['key'],x['k'],cap]['after']
        times.append(dict(cap=cap,waited=sum(x['ticks']>0 for x in z),ticks=sum(x['ticks'] for x in z),
             unknown=sum('?' in x['after'] for x in z),worst=sum(x['worst'] for x in z),paid=sum(x['paid'] for x in z)))
    write(OUT/'early.csv',times)
    print('interfaces',len(detail),'timing choices',len(wait),'counterexamples',len(examples))
def seeds():
    rows=[]
    for i in range(9):
        n=Counter()
        for t,es in logs():
            for k,((start,full),ps) in enumerate(zip(checkpoints(t,es),flight(t,es,'mixed',seed=i)),1):
                ob=visible(start,t['permit'],k,ps)
                K=Knowledge(ob);s=Solver(K);api=Archive(K,ps,full)
                wc=s.opt(K.root)[0]
                a,_,y,_=s.execute(api,'worst');b,_,z,_=s.execute(api,'cheap')
                assert a<=wc and z==y==full.y
                n.update(known=int(not wc),bad_sorted=int(play(ob).y!=y),worst=wc,spent=a,cheap=b,
                         guarantee_two=int(wc<=2),cap=sum(p.capped for p in ps if p.h.k==k))
        rows.append(dict(seed=i,**n))
    write(OUT/'transport_seeds.csv',rows)
    print('transport tapes',len(rows))
if __name__=='__main__':compare();seeds()
