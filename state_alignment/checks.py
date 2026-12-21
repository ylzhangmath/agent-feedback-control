"""Post-protocol challenges, common held-out scores, and bridging live actions to the monitor."""
from forecast import *
from monitor import init,update
from cases import put,event,setup
def surface():
    # Challenge after observing that "more slots, fewer passed" was rare in sampled runs.
    rows=[]
    for t in tasks('mechanism'):
        for damage in [0,1]:
            s=init(t);bits=t['bits']
            for e in setup(t)[:12]:z=update(t,s,e)
            for j in range(4,8):
                update(t,s,event('prepare',j,bits[j]))
                e=put(t,j,bits[j],bug=damage)
                if damage:e['edits'][str(j-4)]=artifact(t,j-4,bits[j-4],True)
                z=update(t,s,e)
                assert z['filled']==j+1 and z['good']==len(targetset(t,bits,s['w']))==(7-j if damage else j+1)
                rows.append(dict(key=t['key'],damage=damage,step=j-3,filled=z['filled'],passed=z['good'],
                    G=z['G'],P=z['P'],delta=z['delta']))
    write(OUT/'surface.csv',rows)
def bridge():
    tasks_by_key={t['key']:t for t in tasks('live')}
    rows=[]
    for a in loadlines(DATA/'agent.jsonl'):
        t=tasks_by_key[a['key']];s=init(t);local=init(t)
        for k,x in enumerate(a['events'],1):
            for field,short in [('goal','g'),('plan','p')]:
                if x[field]!=s[short]:
                    for state in (s,local):update(t,state,event(field,0,x[field][0],signed=1,route=0))
            op,j,b=x['move']
            ev=put(t,j,b) if op=='write' else event(op,j,b,source=0)
            z=update(t,s,ev)
            scoped=update(t,local,dict(ev,fact_version=0))
            assert (scoped['G'],scoped['P'])==(x['align'],x['conform'])
            assert z['good']==len(x['passed']) and z['filled']==x['count'] and sha(s['w'])==x['snapshot']
            rows.append(dict(key=a['key'],step=k,op=op,G=z['G'],G_ref=x['align'],P=z['P'],P_ref=x['conform'],
                   G_scoped=scoped['G'],delta=z['delta'],goal_reset=int(k==13),plan_current=x['valid']))
    write(OUT/'bridge.csv',rows)
def check(src):
    # The exact step number is already public at inference. Use categorical clocks,
    # plus unit 0 status and observed goal revision. No change schedule or suffix flag in X.
    es={a['key']:a['events'] for a in loadlines(DATA/'agent.jsonl')}
    tasks_by_key={t['key']:t for t in tasks('live')}
    out=[]
    for extra in [0,1]:
        y=np.array([r['y']['gain'] for r in src])
        f=np.array([r['fold'] for r in src])
        preds=[]
        for aug in [0,1]:
            states=[]
            for r in src:
                t=r['step'];b,g,p=r['X'];a=es[r['key']][t-1]
                state=[int(t==k) for k in range(6,35,4)]+[int(0 in a['passed']),int(a['goal']!=tasks_by_key[r['key']]['bits'])]
                states.append(b+extra*state+aug*(g+p))
            x=np.array(states);v=np.zeros(len(y))
            for fold in range(4):v[f==fold]=readout(x,y,f!=fold,src)
            preds.append(v)
        gap=(y-preds[0])**2-(y-preds[1])**2
        for label in ['all','stable','changed']:
            mask=np.array([label=='all' or (r['y']['stable_gain']==None)==(label=='changed') for r in src])
            avg,lo,hi,w=cluster([r for r,a in zip(src,mask) if a],gap[mask])
            out.append(dict(extra=extra,subset=label,n=int(mask.sum()),positives=int(y[mask].sum()),
                         brier=w@((preds[0][mask]-y[mask])**2),gain=avg[0],lo=lo[0],hi=hi[0]))
    write(OUT/'phase.csv',out)
def audit():
    read=lambda name:list(csv.DictReader(open(OUT/(name+'.csv'))))
    for z in ('cases','quadrants'):
        last=[r for r in read('memory') if r['source']==z and r['view']=='recursive']
        assert len(last)==5 and all(r['correct']==r['n'] for r in last)
    assert len(read('bridge'))==1045
    assert len(read('unknown'))==288
    assert all('?' in a['partial'] for a in read('unknown'))
    for a in read('branch'):
        assert int(a['pass_all'])==int(a['policy']=='write_now' or int(a['budget'])==2)
    for a in read('forecast'):
        mask=[r for r in read('heldout') if r['label']==a['label'] and r['split']==a['split']]
        assert len(mask)==int(a['n'])
        folds=Counter((r['key'],r['test']) for r in mask)
        assert len(folds)==int(a['tasks'])
        assert all(0<=float(r[a['method']])<=1 for r in mask)
    assert abs(float(read('phase')[0]['gain'])-float(read('increment')[2]['gain']))<1e-8
    assert list(loadlines(DATA/'windows.jsonl'))==list(build())
    for name in ('methods','forecast'):
        for a in read(name):
            for k in ('accuracy','f1','auroc','ap','brier','ece'):
                assert -1e-10<=float(a[k])<=1+1e-10
    print('checked memory, branch, metrics, folds, replay and phase sensitivity')
if __name__=='__main__':bridge();surface();check(list(build()));audit()
