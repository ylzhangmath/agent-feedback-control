"""Whole-task paired resampling and unconditional policy/branch endpoints."""
from control import *
import numpy as np
def grouped(rows,*fields):
    b=defaultdict(list)
    for r in rows:b[tuple(r[c] for c in fields)].append(r)
    return b
def key(r):return r['key'],r['k']
def add(x,*fields):
    return {c:sum(int(r[c] or 0) for r in x) for c in fields}
def tab(name,x):write(OUT/(name+'.csv'),x)
def summarize():
    points=table('points')
    policies=table('policies')
    bykey={key(r):r for r in points}
    runs={k:{key(r):r for r in members} for (k,),members in grouped(policies,'method').items()}
    def val(r,m,c):return int(runs[m][key(r)][c])
    assert all(r['family']==FAMILIES[IDS[r['key']]//12] for r in points)
    rng=np.random.default_rng(134008)
    w=np.column_stack([rng.multinomial(12,[1/12]*12,4000) for _ in range(4)])
    ci=[]
    def boot(group,endpoint,x,f,g=lambda r:1):
        def agg(op):return np.bincount([IDS[r['key']] for r in x],weights=[op(r) for r in x],minlength=48)
        a,b=agg(f),agg(g)
        num,den=w@a,w@b
        valid=den>0
        assert valid.all()
        lo,hi=np.quantile(num/den,[.025,.975])
        ci.append(dict(group=group,endpoint=endpoint,n=len(x),numerator=a.sum(),denominator=b.sum(),
                       estimate=a.sum()/b.sum(),low=lo,high=hi))
    for name in ('diagnosed','safe','exact'):
        boot('direct',name,points,lambda x:int(x[name]))
    boot('direct','safe_given_unknown',points,lambda r:r['diagnosed']=='0' and r['safe']=='1',lambda r:r['diagnosed']=='0')
    boot('direct','unsafe_given_diagnosed',points,lambda r:r['diagnosed']=='1' and r['safe']=='0',lambda r:r['diagnosed']=='1')
    for m in ('first','joint','exact','bulk','plus2'):
        for c in ('guarantee','q','intervention','total'):
            boot('save_vs_'+m,c,points,lambda r:val(r,m,c)-val(r,'safe',c),lambda r:val(r,m,c))
    grid=[]
    for field in ('all','family','phase','op','diagnosed'):
        for (level,),rows in (grouped(points,field).items() if field!='all' else [(('all',),points)]):
            z=add(rows,'diagnosed','safe','exact','before_ok')
            z.update(uncertain_safe=sum(x['diagnosed']=='0' and x['safe']=='1' for x in rows),
              uncertain_exact=sum(x['diagnosed']=='0' and x['exact']=='1' for x in rows),
              diagnosed_unsafe=sum(x['diagnosed']=='1' and x['safe']=='0' for x in rows))
            grid.append(dict(group=field,level=level,n=len(rows),**z,**{m+'_'+c:sum(val(r,m,c) for r in rows)
                 for m in ('safe','exact','first') for c in ('guarantee','total')}))
    tab('strata',grid)
    costs=[];front=[]
    for m,y in runs.items():
        x=list(y.values())
        guaranteed=x[0]['guarantee']!=''
        costs.append(dict(method=m,n=len(x),reserve=add(x,'guarantee')['guarantee'] if guaranteed else '',
            **add(x,'q','intervention','total','ok'),excess=sum(int(r['excess'] or 0) for r in x) if all(r['ok']=='1' for r in x) else '',
            redundant=sum(int(r['excess'] or 0)>0 for r in x) if all(r['ok']=='1' for r in x) else '',
            observed=sum(bool(r['path']) for r in x),unknown_exit=sum('?' in r['diag_after'] for r in x),
            act_unknown=sum('?' in r['diag_after'] and r['arm']!='keep' for r in x),
            **{k:sum(r['arm']==k for r in x) for k in ('keep','fix','plan','both')}))
        if guaranteed and m!='oracle':
            for b in range(11):
                accepted=[r for r in x if int(r['guarantee'])<=b]
                front.append(dict(method=m,budget=b,guaranteed=len(accepted),withheld=1728-len(accepted),
                    **add(accepted,'q','intervention','total','ok'),uncertain=sum('?' in r['diag_after'] for r in accepted)))
    tab('costs',costs);tab('budgets',front)
    tab('profiles',[dict(profile=pr,n=len(z),**add(z,'diagnosed','safe','exact','safe_guarantee','safe_q','safe_total',
         'exact_guarantee','exact_q','exact_total')) for (pr,),z in grouped(table('channels'),'profile').items()])
    tab('prices',[dict(tariff=pr,method=m,**add(z,'guarantee','q','intervention','total','excess'),
        uniform_total=sum(float(v['uniform_value'] or 0) for v in z) if m=='mean' else '',
        **{j:sum(r['reason']==j for r in z) for j in ['stop','cheaper','no_common','slack']})
        for (pr,m),z in grouped(table('price_paths'),'tariff','method').items()])
    # Link only commands with the same concrete value and plan as the successful intervention branch.
    obs=table('followup')
    records={(key(x),x['arm'],int(x['h'])):x for x in obs}
    ix=[bykey[key(x)] for x in obs if x['arm']=='keep' and x['h']=='0']
    assert len(ix)==144
    groups={'all':ix,'terminal':[x for x in ix if x['k']=='30'],
            'uncertain_stop':[x for x in ix if x['safe']=='1' and x['diagnosed']=='0'],
            'mandatory':[x for x in ix if x['safe']=='0']}
    curves=[]
    for group,jobs in groups.items():
        for m in ('keep','fix','plan','both','safe','exact','plus2','joint','first','mean'):
            def result(r,h):
                arm=m
                if m not in ('keep','fix','plan','both'):
                    d=runs[m][key(r)];arm=d['arm'];parts=d['command'].split('/')
                    now=records[key(r),'keep',0]
                    if arm in ('plan','both'):assert parts[-1]==now['goal']
                    if arm in ('fix','both'):assert parts[1]==now['goal'][int(r['j'])]
                return records[key(r),arm,h]
            for h in range(7):
                values=[result(x,h) for x in jobs]
                def diff(x,c):return int(result(x,h)[c])-int(records[key(x),'keep',h][c])
                changes=[diff(x,'passed') for x in jobs]
                curves.append(dict(group=group,method=m,h=h,n=len(jobs),**add(values,'passed','legal','complete','local'),
                    better=sum(i>0 for i in changes),same=changes.count(0),worse=sum(i<0 for i in changes),
                    delta=sum(changes),changed_complete=sum(diff(x,'complete') for x in jobs)))
                if group in ('all','terminal') and m in ('both','safe','exact') and h in (0,3,6):
                    for c in ('passed','legal','complete'):boot(group+'_'+m+'_'+str(h),c,jobs,lambda r:diff(r,c))
    tab('curves',curves);tab('paired',ci)
    print('branch strata', {g:len(z) for g,z in groups.items()},'paired intervals',len(ci))
if __name__=='__main__':summarize()
