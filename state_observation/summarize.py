"""Paired endpoints. Intervals resample whole tasks within each of the four families."""
from feed import *
import numpy as np

def group(rows, *keys):
    groups=defaultdict(list)
    for r in rows:groups[tuple(r[c] for c in keys)].append(r)
    return groups
def total(rows,*cols):
    return {c:sum(int(r[c]) for r in rows) for c in cols}
def resolved(r,field='direct'):return int('?' not in r[field])
def wrong(r,field):return int(r[field]!=r['truth'])
def match(R,**args):
    return [r for r in R if all(r[k]==str(v) for k,v in args.items())]
def ratio(a,b):return a/b if b else ''
def metrics(rows,mode,j):
    z=Counter((r['truth'][j],r[mode][j]) for r in rows if r['truth'][j]!='.')
    n=sum(z.values())
    tp,fp,tn,fn,up,un=(z[x,y] for x,y in ['11','01','00','10','1?','0?'])
    d=n-up-un
    return dict(method=mode,axis=AXES[j],n=n,positive=tp+fn+up,known=d,unknown=up+un,missed_positive=up,
                tp=tp,tn=tn,fp=fp,fn=fn,coverage=ratio(d,n),accuracy_known=ratio(tp+tn,d),
                precision=ratio(tp,tp+fp),recall_known=ratio(tp,tp+fn),f1_known=ratio(2*tp,2*tp+fp+fn),
                positive_coverage=ratio(tp+fn,tp+fn+up),recovered=ratio(tp,tp+fn+up))
def summarize():
    views=read('trace');pay=read('payments');bud=read('budget_paths');wait=read('wait_paths')
    mix=match(views,profile='mixed');cost=match(pay,profile='mixed')
    perf=[];ax=[];unc=[];fees=[];front=[];timepoints=[];sensitivity=[]
    groups=[(dict(profile=p,family='all'),match(views,profile=p),match(pay,profile=p)) for p in PROFILES]
    groups.extend((dict(profile='mixed',family=name),match(mix,family=i),match(cost,family=i)) for i,name in enumerate(FAMILIES))
    for tag,X,Y in groups:
        n=len(X)
        gap=sum(x['unseen']!='0' for x in X)
        ua=sum(1-resolved(x) for x in X)
        assert ua==sum(int(r['need']) for r in Y)
        perf.append(dict(**tag,n=n,**total(X,'headers','new_lost','new_delay','cap','permuted'),gap=gap,
          certain_gap=gap-ua,unknown=ua,known=n-ua,partial=sum('?' in x['direct'] and any(y in '01' for y in x['direct']) for x in X),
          bad_callback=sum(wrong(x,'arrival') for x in X),bad_sorted=sum(wrong(x,'ordered') for x in X),
          error_certain=sum(any(v!='?' and v!=w for v,w in zip(r['direct'],r['truth'])) for r in X)))
        assert not perf[-1]['error_certain']
        fees.append(dict(**tag,n=n,need=ua,**total(Y,'fixed_bulk','bulk_spent','cheap_spent','static','worst','worst_spent','mean_spent'),
                         static_higher=sum(int(r['static'])>int(r['worst']) for r in Y),
                         uniform_cost=sum(float(r['uniform_opt']) for r in Y),
                         uniform_worst=sum(float(r['uniform_worst_tree']) for r in Y)))
        for j,a in enumerate(AXES):
            for mode in ['arrival','ordered','direct']:ax.append(dict(**tag,**metrics(X,mode,j)))
            u=[(float(r['p'+a]),int(r['truth'][j])) for r in X if r['direct'][j]=='?']
            if not u:continue
            # Diagnostic only. These task frequencies are never supplied to the controller.
            bins=defaultdict(float)
            for p,y in u:bins[min(9,int(10*p))]+=p-y
            unc.append(dict(**tag,axis=a,n=len(u),frequency=sum(y for p,y in u)/len(u),p_uniform=sum(p for p,y in u)/len(u),
              brier=sum((p-y)**2 for p,y in u)/len(u),ece10=sum(map(abs,bins.values()))/len(u),
              forced_wrong=sum((p>=.5)!=y for p,y in u),all_negative_wrong=sum(y for p,y in u)))
    for (b,m),X in group(bud,'budget','method').items():
        guarantee=sum(int(r['robust']) for r in X)
        front.append(dict(budget=b,method=m,n=len(X),guarantee_possible=guarantee,complete=sum(resolved(r,'after') for r in X),
                     **total(X,'spent'),**{a:sum(r['after'][j] in '01' for r in X) for j,a in enumerate(AXES)}))
    for (w,),X in group(wait,'wait').items():
        Y=[r for r in X if r['need']=='1']
        timepoints.append(dict(wait=w,n=len(X),initial_need=len(Y),young=sum(int(r['young']) for r in Y),
            unknown=sum(1-resolved(r,'after') for r in X),remaining_gap=sum(int(r['unresolved'])>0 for r in X),
            **total(X,'worst','spent')))
    for filename,var,cols in [('tariffs','tariff',['need','worst','paid','static']),('anchors','span',['direct','worst','paid','refresh','capped']),
                               ('axis_paths','axis',['need','worst','spent'])]:
        for (v,),X in group(read(filename),var).items():
            first=Counter('all' if r['first']=='all' else r['first'][0] for r in X if r.get('first'))
            sensitivity.append(dict(kind=var,level=v,n=len(X),**{q:total(X,q)[q] if q in cols else '' for q in
                  ['need','direct','worst','spent','paid','static','refresh','capped']},
                  **{q:first[q] if first else '' for q in ['A','B','U','P','G','L','W','all']}))
    for name,rows in [('profiles',perf),('axis',ax),('uncertainty',unc),('costs',fees),('frontier',front),
                         ('deadline',timepoints),('sensitivity',sensitivity)]:write(OUT/(name+'.csv'),rows)
    # The same random weights multiply each paired numerator and denominator. Task IDs already ordered by family.
    assert all(t['d']==i//12 for i,t in enumerate(TASKS))
    random=np.random.default_rng(121144)
    weights=np.column_stack([random.multinomial(12,[1/12]*12,4000) for _ in range(4)])
    intervals=[]
    def ci(name,rows,f,g=lambda r:1):
        def count(func):
            return np.bincount([IDS[r['key']] for r in rows],weights=[func(r) for r in rows],minlength=48)
        a,b=count(f),count(g)
        assert (weights@b>0).all()
        lo,hi=np.quantile((weights@a)/(weights@b),[.025,.975])
        intervals.append(dict(metric=name,num=a.sum(),den=b.sum(),estimate=a.sum()/b.sum(),low=lo,high=hi))
    ci('shuffled_error_removed',match(views,profile='shuffled'),lambda r:wrong(r,'arrival')-wrong(r,'ordered'))
    ci('mixed_error_removed',mix,lambda r:wrong(r,'arrival')-wrong(r,'ordered'))
    ci('sorted_error',mix,lambda r:wrong(r,'ordered'))
    ci('direct_joint',mix,resolved)
    ci('direct_if_gap',[r for r in mix if r['unseen']!='0'],resolved)
    for j,a in enumerate(AXES):
        ci('direct_'+a,[r for r in mix if r['truth'][j]!='.'],lambda r:int(r['direct'][j]!='?'))
    ci('price',cost,lambda r:int(r['worst_spent']))
    for key in ('cheap_spent','bulk_spent','static'):
        ci('saving_vs_'+key,cost,lambda r:int(r[key])-int(r['worst_spent']),lambda r:int(r[key]))
    ci('guarantee_saving',cost,lambda r:int(r['static'])-int(r['worst']),lambda r:int(r['static']))
    for b in (1,2,3,4):
        x=match(bud,budget=b,method='budget')
        other={(r['key'],r['k']):r for r in match(bud,budget=b,method='cheap')}
        ci('budget_gain_'+str(b),x,lambda r:resolved(r,'after')-resolved(other[r['key'],r['k']],'after'))
        ci('budget_certified_'+str(b),x,lambda r:int(r['robust']))
    for w in [1,3]:
        after=match(wait,wait=w)
        base={(r['key'],r['k']):r for r in match(wait,wait=0)}
        ci('wait_gain_'+str(w),after,lambda r:resolved(r,'after')-resolved(r,'initial'))
        ci('wait_price_'+str(w),after,lambda r:int(base[r['key'],r['k']]['spent'])-int(r['spent']))
    write(OUT/'paired.csv',intervals)
    print('summarized',len(views),'views,',len(intervals),'paired estimates')
if __name__=='__main__':summarize()
