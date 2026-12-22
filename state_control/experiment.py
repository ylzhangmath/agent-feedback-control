"""R13 same-point interventions, joint cost, and paired observation stress tests."""
from control import *
import time
def entry(t,k):
    return dict(key=t['key'],family=FAMILIES[t['d']],k=k,phase=(k-1)//12+1)
def measure(p,t,full,api,a,paid,path,s,scale=1):
    ref=p.fee(p.best[api.idx])
    valid,local,n=assess(t,full.state,p.op,p.j,a)
    ok=valid*local
    fee=p.fee(a)
    return dict(q=paid,intervention=fee*scale,total=paid+fee*scale,excess=(fee-ref)*scale if ok else '',
         arm=a.arm,command=a.text(),path=path,worlds_after=s.bit_count(),diag_after=symbols(p.K.certain(s)),
         valid=valid,local=local,passed=n,ok=ok)
def simulate(tree,t,full,api):
    p=tree.p;K=p.K;v,act=tree.solve(K.root)
    bound=tree.bounds(K.root) if tree.expected else v
    d=measure(p,t,full,api,*tree.execute(api),tree.act_scale)
    assert d['ok'] and d['total']<=bound and d['excess']<=tree.slack*tree.act_scale
    if tree.mode in ('first','joint'):assert '?' not in d['diag_after']
    if tree.slack==0:assert d['command']==p.best[api.idx].text()
    return dict(guarantee=bound,uniform_value=v/K.n if tree.expected else '',**d)
def witness(p,key,k,kind,slack):
    K=p.K
    if kind=='uncertain_common':
        j=next(i for i in range(3) if K.ambiguous(K.root)&(1<<i))
        pair=K.witness(j)
    else:pair=p.pair(slack)
    if not pair:return None
    rows=[]
    for i in pair:
        s=p.states[i]
        rows.append(dict(fill=K.values[i],diagnosis=symbols(K.y[i]),goal=s.goal,plan=s.plan,
            current=s.product[p.j],prepared=(p.j,s.goal[p.j]) in s.cert,minimum=p.best[i].text(),
            allowed=[a.text() for c,a,m in p.options(slack) if m>>i&1]))
    return dict(kind=kind,key=key,k=k,op=p.op,j=p.j,slack=slack,
        gaps=[h.name() for h in K.gaps],candidates=rows)
def run():
    rows=[];routes=[];prices=[];channels=[];witnesses={}
    prev={(r['key'],int(r['k'])):r for r in table('trace',OBS/'results') if r['profile']=='mixed'}
    clock=time.monotonic()
    for profile in ['mixed','ordered','shuffled','loss','delay','control']:
        for t,k,o,ps,full in cases(profile):
            meta=entry(t,k)
            p=Problem(o);K=p.K;s=K.root;api=Archive(K,ps,full)
            assert p.states[api.idx]==full.state
            direct=symbols(K.certain(s));diag=int('?' not in direct)
            robust=Tree(p);strict=Tree(p,0)
            feasible=robust.stop(s);common=strict.stop(s)
            assert bool(common)==(len(set(p.best))==1)
            assert not common or feasible
            r=simulate(robust,t,full,api);e=simulate(strict,t,full,api)
            channels.append(dict(**meta,profile=profile,diagnosed=diag,safe=int(bool(feasible)),exact=int(bool(common)),
                          **{nm+fld:d[fld] for nm,d in (('safe_',r),('exact_',e)) for fld in ('guarantee','q','intervention','total')}))
            if profile!='mixed':continue
            before=prev[t['key'],k]
            assert before['direct']==direct and int(before['worlds'])==K.n and before['truth']==symbols(full.y)
            ref=p.best[api.idx]
            zero=assess(t,full.state,p.op,p.j,Command())
            assert zero[0]==1-full.y[1]
            rows.append(dict(**meta,op=p.op,j=p.j,gaps=before['gaps'],worlds=K.n,direct=direct,truth=symbols(full.y),
                          diagnosed=diag,safe=int(bool(feasible)),exact=int(bool(common)),min_safe=encode(feasible),
                          direct_fee=feasible[0] if feasible else '',min_exact=encode(common),
                          oracle=ref.text(),oracle_arm=ref.arm,oracle_fee=p.fee(ref),before_ok=zero[0]*zero[1],before_passed=zero[2],
                          n_diagnoses=len(set(K.y)),n_commands=len(set(p.best)),distinct_goals=len(set(st.goal for st in p.states))))
            kinds=[('uncertain_common',not diag and common and common[0]>0,0),
                   ('diagnosed_unsafe',diag and not feasible,99),
                   ('possible_waste',feasible and not common,0)]
            for typ,select,slack in kinds:
                if select and typ not in witnesses:
                    info=witness(p,t['key'],k,typ,slack)
                    if info:witnesses[typ]=info
            trees={'safe':robust,'exact':strict,'plus1':Tree(p,1),'plus2':Tree(p,2),
                'mean':Tree(p,mode='mean'),'mean_exact':Tree(p,0,'mean'),
                'joint':Tree(p,mode='joint'),'first':Tree(p,mode='first'),
                'joint_exact':Tree(p,0,'joint'),'first_exact':Tree(p,0,'first')}
            computed={}
            for method,tree in trees.items():
                z=r if method=='safe' else e if method=='exact' else simulate(tree,t,full,api)
                computed[method]=z
                why=describe(p,tree) if tree.mode in ('worst','mean') else 'diagnose' if not diag else 'control'
                routes.append(dict(**meta,method=method,reason=why,**z))
            for order in [('safe','plus2','plus1','exact'),('safe','joint','first'),('exact','joint_exact','first_exact')]:
                vals=[computed[q]['guarantee'] for q in order];assert vals==sorted(vals)
            for name,a,c,path,subset,guarantee in [
               ('oracle',ref,0,'',1<<api.idx,p.fee(ref)),
               ('bulk',ref,5 if K.n>1 else 0,'all' if K.n>1 else '',1<<api.idx,(5 if K.n>1 else 0)+robust.aggregate(s)),
               ('skip',minimum(play(o).state,p.op,p.j,o.permit),0,'',s,''),
               ('keep',Command(),0,'',s,''),
               ('stop_only',feasible[1] if feasible else None,0,'',s,feasible[0] if feasible else '')]:
                if a is None:continue
                z=measure(p,t,full,api,a,c,path,subset)
                routes.append(dict(**meta,method=name,reason='baseline',guarantee=guarantee,uniform_value='',**z))
            for label,qs,ac in [('base',1,1),('query_x3',3,1),('act_x3',1,3)]:
                for m,mode in [('safe','worst'),('mean','mean'),('exact','worst')]:
                    tr=trees[m] if label=='base' else Tree(p,0 if m=='exact' else 99,mode,qs,ac)
                    z=computed[m] if label=='base' else simulate(tr,t,full,api)
                    prices.append(dict(**meta,tariff=label,method=m,reason=describe(p,tr),
                       **{v:z[v] for v in ['guarantee','uniform_value','q','intervention','total','excess']}))
            if k==36 and t['key'].endswith('11'):print('mixed',t['key'],round(time.monotonic()-clock,1),flush=True)
        print(profile,len(channels),round(time.monotonic()-clock,1),flush=True)
    write(OUT/'points.csv',rows);write(OUT/'policies.csv',routes)
    write(OUT/'price_paths.csv',prices);write(OUT/'channels.csv',channels)
    save(DATA/'witnesses.jsonl',witnesses.values())
    print('witnesses',list(witnesses),'policies',len(routes))
if __name__=='__main__':run()
