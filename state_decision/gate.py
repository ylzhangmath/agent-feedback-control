"""A selective probability display. Estimates of reliability come only from the audit fold."""
from collections import defaultdict
import numpy as np
from metrics import EVENTS,WINDOWS,bins,ece,rnd,T,L


def screen(units,runs,y,q):
    """Absolute residual + cluster standard error. No independent-checkpoint assumption."""
    n=len(q)
    u,idx,counts=np.unique(units,return_inverse=True,return_counts=True)
    g=len(u)
    nr=len(np.unique(runs))
    pos=len(set(units[y==1]))
    neg=len(set(units[y==0]))
    eff=n*n/(counts@counts) if n else 0.
    enough=nr>=15 and g>=8 and eff>=6 and min(pos,neg)>=3
    center=(q-y).mean() if n else None
    upper=np.inf
    se=None
    if g>=2:
        totals=np.bincount(idx,(q-y)-center)
        se=np.sqrt((totals@totals)*g/(g-1))/n
        if enough:
            upper=abs(center)+1.645*se
    return upper,dict(audit_n=n,audit_runs=nr,audit_units=g,effective=rnd(eff),positive=pos,negative=neg,
                      residual=rnd(center) if n else '',se=rnd(se) if se is not None else '',
                      upper=rnd(upper) if enough else '',enough=int(enough))


def audit_fold(d,mode,fold,audit,test,check,pools,fallback,seen,book,tables):
    for scenario in WINDOWS:
        model='phase' if scenario=='all' else scenario
        zones=range(3) if scenario=='all' else [0]
        for zone in zones:
            scope=(d.phases==zone) if scenario=='all' else d.labels[scenario]
            ia=audit[scope[audit]]
            it=test[scope[test]]
            for event,col in EVENTS.items():
                a,t=ia,it
                if col==L:
                    a=ia[d.meta['floor'][ia]==0]
                    t=it[d.meta['floor'][it]==0]
                key=(scenario,event)
                score,cell=book[key]
                q=check[model][a,col]
                z=pools[model][t,col]
                assert np.isfinite(q).all() and np.isfinite(z).all()
                for level in range(5):
                    aa=a[bins(q)==level]
                    tt=t[bins(z)==level]
                    up,stat=screen(d.unit[aa],d.run[aa],d.truth[aa,col],check[model][aa,col])
                    assert np.isnan(score[tt]).all()
                    score[tt]=np.where(fallback[model][tt],np.inf,up)
                    cell[tt]=100*fold+10*zone+level
                    tables['audit'].append(dict(part=d.p,mode=mode,fold=fold,view=scenario,target=event,
                                     zone=zone,bin=level,**stat))


def select(d,mode,pools,ids,seen,fallback,book,tables):
    terminal_gate=np.zeros(len(d.code),bool)
    for scenario in WINDOWS+(['stress29','stress30','stress31'] if d.p=='B' else []):
        stress=scenario.startswith('stress')
        name='all' if stress else scenario
        model='phase' if name=='all' else name
        if stress:
            ix=np.flatnonzero(d.meta['branch']&(d.meta['k']==int(scenario[-2:])))
        else:
            ix=ids if name=='all' else ids[d.labels[name][ids]]
        for target,col in EVENTS.items():
            active=ix if col!=L else ix[d.meta['floor'][ix]==0]
            if not len(active):
                continue
            score,cell=book[name,target]
            u=score[active]
            known=seen[active]
            groups=cell[active]
            assert not np.isnan(u).any() and min(groups)>=0
            q=pools[model][active,col]
            y=d.truth[active,col]
            base=pools['point'][active,col]
            meta=dict(part=d.p,mode=mode,view=scenario,target=target)
            if col==T and name=='all':
                terminal_gate[active]=known&(u<=.10)
            # Only at this point are test labels consulted. They cannot affect the gate.
            # Never pool a rejected novel family into the residual of an accepted cell.
            _,i0,n0=np.unique(groups,return_inverse=True,return_counts=True)
            ungated_gap=abs(np.bincount(i0,q-y)/n0)[i0]
            keys,index,size=np.unique(groups*2+known,return_inverse=True,return_counts=True)
            gaps=np.abs(np.bincount(index,q-y)/size)
            nr=np.zeros(len(keys),int)
            for j,code in enumerate(keys):
                k=code//2
                m=index==j
                nr[j]=len(np.unique(d.run[active[m]]))
                v=u[m][0]
                assert np.all(u[m]==v)
                tables['cells'].append(dict(**meta,fold=k//100,zone=k//10%10,bin=k%10,n=int(size[j]),
                        runs=int(nr[j]),known=int(known[m].sum()),upper=rnd(v) if np.isfinite(v) else '',
                        forecast=rnd(q[m].mean()),observed=rnd(y[m].mean()),gap=rnd(gaps[j])))
            for tolerance in [.05,.10,.15]:
                statistical=u<=tolerance
                ok=statistical&known
                if tolerance==.10 and col==T and not stress:
                    # Post-hoc heterogeneity check. Do not expose it to the decision rule.
                    families,family_id=np.unique(d.meta['game'][active],return_inverse=True)
                    buckets=family_id*100+groups%100
                    for bucket in np.unique(buckets[ok]):
                        use=ok&(buckets==bucket)
                        tables['subgroups'].append(dict(**meta,game=families[bucket//100],
                            zone=bucket//10%10,bin=bucket%10,n=int(use.sum()),
                            runs=len(np.unique(d.run[active[use]])),forecast=rnd(q[use].mean()),
                            observed=rnd(y[use].mean()),gap=rnd(abs((q-y)[use].mean()))))
                big=nr[index]>=10
                bad=gaps[index]>tolerance
                def avg(x,s):
                    return rnd(x[s].mean()) if s.any() else ''
                info=dict(**meta,tolerance=tolerance,structural=len(ix)-len(active),n=len(y),
                    unseen=int((~known).sum()),fallback=int((known&fallback[model][active]).sum()),
                    unsupported=int((known&~fallback[model][active]&~np.isfinite(u)).sum()),
                    uncertain=int((known&np.isfinite(u)&~statistical).sum()),
                    accepted=int(ok.sum()),coverage=rnd(ok.mean()),runs=len(np.unique(d.run[active[ok]])),
                    groups=len(np.unique(d.cluster[active[ok]])),stat_only=int(statistical.sum()),
                    stat_ece=ece(y[statistical],q[statistical]),stat_bad=avg(ungated_gap>tolerance,statistical),
                    bad=avg(bad,ok),big=int((big&ok).sum()),bad_big=avg(bad,ok&big),
                    accepted_base=avg((base-y)**2,ok),accepted_base_ece=ece(y[ok],base[ok]),
                    accepted_forecast=avg(q,ok),accepted_rate=avg(y,ok))
                assert sum(info[k] for k in ['unseen','fallback','unsupported','uncertain','accepted'])==len(y)
                for tag,use in [('all',np.ones(len(y),bool)),('accepted',ok),('unknown',~ok)]:
                    info[tag+'_brier']=avg((q-y)**2,use)
                    info[tag+'_ece']=ece(y[use],q[use])
                tables['gate'].append(info)
    return terminal_gate
