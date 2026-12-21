"""R8 audit. Rebuild labels and strictly past features. Check task grouping and selected predictions."""
from models import *
import csv
def audit(g):
    d=base(g);f=split(d,'task');y=d['y'];n=len(y)
    a=dict(np.load(DATA/(g+'.npz')))
    pred=dict(np.load(OUT/(g+'_pred.npz')))
    assert np.array_equal(pred.pop('folds'),f)
    assert len(set(zip(d['task'],f)))==len(set(d['task']))
    for v in pred.values():assert v.shape==(n,) and np.all((v>=0)&(v<=1))
    count=0;h=hashlib.sha256();cut=0
    for row in streams(g):
        ev=row['events']
        for t in range(10,len(ev),10):
            j=min(t+10,len(ev))
            assert (row['rid'],row['task'],t)==(d['rid'][count],d['task'][count],d['step'][count])
            if g=='software':label=row['passed'] and len(ev)-t<=10
            elif g=='executions':
                was,now=map(set,[row['marks'][t-1],row['marks'][j-1]])
                label=bool(row['passed']) if j==len(ev) else not was-now and bool(now-was)
            else:label=ev[j-1][4]>ev[t-1][4]
            assert y[count]==label
            h.update(json.dumps([row['rid'],row['task'],t,int(label),int(f[count])]).encode()+b'\n')
            prev=ev[:t-1]  # truncate before the current event
            if g=='public':
                assert np.allclose(a['Z'][count],oldview(prev[-1]))
            if g!='software':
                vals=[e[4] for e in prev[-9:]]
                assert abs(sum(b>c for c,b in zip(vals,vals[1:]))/9-a['rise'][count,0])<1e-6
                assert abs(sum(b<c for c,b in zip(vals,vals[1:]))/9-a['G9'][count,1])<1e-6
            if g!='public' or count%41==0:
                for k in K[1:]:
                    for key,v in block(prev,g,k).items():assert np.array_equal(np.array(v,'f'),a[key+str(k)][count])
                cut+=1
            count+=1
    assert n==count
    X,masks=build_design(g)
    for l,r in zip(LEVELS,LEVELS[1:]):
        assert set(masks[l+'.0']['cols'])<set(masks[r+'.0']['cols'])
    for key,m in masks.items():
        if m['l']=='words':continue
        tail=key.split('.')[1]
        columns=lambda lev:set(masks[lev+'.'+tail]['cols'])-set(masks[lev+'.0']['cols'])
        assert columns('S0')==columns('S1')==columns('S2')==columns('S3')
    # Recompute decisions using inner scores, and the outer predictions from those frozen choices.
    table=list(csv.DictReader(open(OUT/(g+'_selection.csv'))))
    scores=list(csv.DictReader(open(OUT/(g+'_inner.csv'))))
    for fold in range(4):
        chosen={r['policy']:r['chosen'] for r in table if int(r['fold'])==fold}
        costs={r['candidate']:float(r['validation']) for r in scores if int(r['fold'])==fold}
        def pick(valid):
            return min((k for k,v in masks.items() if valid(v)),key=lambda k:(costs[k],masks[k]['k'],masks[k]['n'],k))
        assert chosen['common']==pick(lambda m:m['l'] in LEVELS)
        for l in LEVELS:
            for k in K:
                assert chosen[l+'_upk'+str(k)]==pick(lambda m:m['l'] in LEVELS and m['l']<=l and m['k']<=k)
                assert chosen[l+'_k'+str(k)]==pick(lambda m:m['l']==l and m['k']<=k)
            for letter in groups(g):assert letter not in masks[chosen[l+'_no'+letter]]['g']
        tr=np.flatnonzero(f!=fold);te=np.flatnonzero(f==fold)
        mm={k:v for k,v in masks.items() if k in set(chosen.values())}
        qp=estimate(X,mm,y,tr,weights(d,tr),te)
        for key,selected in chosen.items():
            assert np.max(np.abs(qp[:,list(mm).index(selected)]-pred[key][te]))<2.e-6
    w=weights(d,np.arange(n))
    error={k:w@((q-y)**2) for k,q in pred.items()}
    for r in csv.DictReader(open(OUT/(g+'_risk.csv'))):
        if r['section']=='all':assert abs(error[r['model']]-float(r['brier']))<1.e-7
    for r in csv.DictReader(open(OUT/(g+'_budgets.csv'))):
        assert abs(float(r['brier'])-float(r['ref_brier'])-float(r['loss']))<1.e-7
    robust=dict(np.load(OUT/(g+'_robust.npz')))
    if g!='software':
        q=np.load(R7/'results'/(g+'_task_y.npz'))
        assert abs(w@((robust['log_S2_bridge']-y)**2)-w@((q['SGRFP']-y)**2))<.00001
        assert abs(w@((robust['log_S2_now']-y)**2)-w@((q['S']-y)**2))<.00001
    for p in (robust,dict(np.load(OUT/(g+'_compact.npz')))):
        assert all(np.isfinite(v).all() and len(v)==n for v in p.values())
    return dict(group=g,windows=n,positive=int(y.sum()),runs=len(set(d['rid'])),tasks=len(set(d['task'])),
                risk_sha256=h.hexdigest(),reconstructed_prefixes=cut,candidates=len(masks),held_out_forecasts=len(pred),
                Brier_reference=error['common'],Brier_base=error['base'])
if __name__=='__main__':
    rows=[]
    for g in SIZES:
        a=audit(g);rows.append(a);print(a,flush=True)
    write(OUT/'audit.csv',rows)
