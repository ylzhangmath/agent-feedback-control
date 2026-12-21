"""Post-hoc phase checks, including composition within the same tasks, not causal tests."""
from followup import *
def check(group):
    d=load(group)
    main=dict(np.load(OUT/(group+'_task_y.npz')))
    test=d['step']>10
    change=test&(d['phase']!=np.roll(d['phase'],1))
    same=test&~change
    basic=np.column_stack([d['B'],d['C'],d['V'],onehot(d['_kind']),onehot(d['_agent'])])
    x={'s':basic,'prior':np.roll(onehot(encode(d['phase'])),1,axis=0)*test[:,None],
       'change':change[:,None],'l':np.column_stack([d[k] for k in GR])}
    estimates=customcv(d,x,{'flag':['s','change'],'prior':['s','change','prior'],'prior_L':['s','change','prior','l']})
    tests=[('S','flag'),('S','prior'),('prior','prior_L'),('S','use_at_change'),('S',FULL),('fine','fine_L')]
    for key in ['S',FULL,'fine','fine_L','SG','SR','SF','SP','best','noG','noR','noF','noP']:
        estimates[key]=main[key]
    for k in GR:tests.extend([('S','S'+k),('no'+k,'best')])
    estimates['use_at_change']=np.where(change,main[FULL],main['S'])
    if group!='pilot':
        other=dict(np.load(OUT/(group+'_nonlinear.npz')))
        estimates.update(non=other['S'],non_L=other[FULL])
        tests+= [('non','non_L')]
    res=compare(d,estimates,tests,subsets=[('all',np.ones(len(test),bool)),('different',change),('same',same)])
    write(OUT/(group+'_phasecheck.csv'),res)
    print(group)
    for row in res:
        if row['section']=='same' or (row['section']=='all' and row['right'] not in ('prior','use_at_change')):continue
        print(row['section'],row['left'],row['right'],*[round(row[k],5) for k in ['delta','lo','hi']])
    # Difference of two task means, only in tasks represented in both strata
    losses=np.column_stack([(estimates[k]-d['y'])**2 for k in estimates])
    a,f,j=task_table(d,np.flatnonzero(change),losses)
    b,g,k=task_table(d,np.flatnonzero(same),losses)
    common,u,v=np.intersect1d(j,k,return_indices=True)
    assert np.array_equal(f[u],g[v])
    diff=a[u]-b[v];weights0=1/np.bincount(f[u])[f[u]];weights0/=weights0.sum()
    out=[]
    for left,right in tests:
        z=diff[:,list(estimates).index(left)]-diff[:,list(estimates).index(right)]
        lo,hi=np.quantile(boot(f[u])@z,[.025,.975])
        out.append(dict(tasks=len(common),left=left,right=right,difference=weights0@z,lo=lo,hi=hi))
        if right==FULL:print('interaction',out[-1])
    write(OUT/(group+'_phase_interaction.csv'),out)
if __name__=='__main__':
    for group in sys.argv[1:]:check(group)

