"""Pairs, phase changes and risk sets. All matching keys are from the current observation."""
from followup import *
from collections import defaultdict,Counter
from itertools import combinations
def pairs(group,d,p):
    public=group=='public'
    seed={}
    if public:
        for src in FILES:
            for row in stream(src):seed[row['rid']]=row['seed']
        exact=np.load(DATA/'sketch.npz')['exact']
    else:
        exact={}
        for row in map(json.loads,(BASE/(group+'.jsonl')).read_text().splitlines()):
            for t in range(10,len(row['log']),10):
                exact[(row['key']+'.'+str(row['run']),t)]=row['log'][t-1][-1]
    states=np.column_stack([d[k] for k in 'BCV'])
    hist=np.column_stack([d[k] for k in GR])
    groups=defaultdict(list)
    for i,key in enumerate(states):
        groups[(d['_task'][i],d['_agent'][i],key.tobytes())].append(i)
    rows=[]
    cnt=Counter()
    for ids in groups.values():
        for i,j in combinations(ids,2):
            assert d['rid'][i]!=d['rid'][j] and d['phase'][i]==d['phase'][j] and d['step'][i]==d['step'][j]
            rid1,rid2=d['rid'][i],d['rid'][j]
            same_seed=(not public) or seed[rid1]==seed[rid2]
            t=d['step'][i]
            same_now=(exact[i]==exact[j] if public else exact[(rid1,t)]==exact[(rid2,t)])
            diff=not np.array_equal(hist[i],hist[j])
            prefix='same' if same_seed else 'other'
            cnt[prefix]+=1
            if same_now:cnt[prefix+'_exact']+=1
            if not diff:continue
            assert abs(float(p['S'][i]-p['S'][j]))<1e-5
            rows.append(dict(task=d['task'][i],phase=d['phase'][i],step=t,model=d['agent'][i],
                same_seed=int(same_seed),same_observation=int(same_now),first=rid1,second=rid2,
                G1=round(d['G'][i,0]*10),G2=round(d['G'][j,0]*10),
                R1=round(d['R'][i,0]*10),R2=round(d['R'][j,0]*10),
                F1=round(d['F'][i,0]*10),F2=round(d['F'][j,0]*10),
                S=p['S'][i],L1=p[FULL][i],L2=p[FULL][j],Y1=d['y'][i],Y2=d['y'][j]))
            cnt[prefix+'_diff']+=1
            cnt[prefix+'_diverge']+=int(d['y'][i]!=d['y'][j])
            if same_now:
                cnt[prefix+'_exact_diff']+=1
                cnt[prefix+'_exact_diverge']+=int(d['y'][i]!=d['y'][j])
    print(group,'pairs',cnt)
    if rows:write(OUT/(group+'_pairs.csv'),rows)
    (OUT/(group+'_pair_counts.json')).write_text(json.dumps(cnt,indent=2)+'\n')
def transitions(group,d,p):
    # Change at the sampled checkpoints, not necessarily the first intra-window switch.
    prev=np.roll(d['phase'],1)
    keep=d['step']>10
    assert np.all(np.roll(d['rid'],1)[keep]==d['rid'][keep])
    subsets=[('first',~keep),('repeat',keep&(prev==d['phase'])),('changed',keep&(prev!=d['phase']))]
    for a in np.unique(prev):
        for b in np.unique(prev):
            subsets.append((a+' -> '+b,keep&(prev==a)&(d['phase']==b)))
    preds={k:p[k] for k in ('S',FULL,'SG','memory','best','noG')}
    report=compare(d,preds,[('S',FULL),('SG',FULL),('memory',FULL),('noG','best')],subsets=subsets)
    write(OUT/(group+'_switch.csv'),report)
    for row in report:
        if row['left']=='S':print(row['section'],row['tasks'],row['windows'],row['positives'],round(row['delta'],5))
    stats=[]
    for k in ['all',*np.unique(d['kind'])]:
        ok=(d['kind']==k) if k!='all' else np.ones(len(keep),bool)
        num=len(np.unique(d['rid'][ok]))
        for name in np.unique(d['phase']):
            sub=ok&(d['phase']==name)
            entered=len(np.unique(d['rid'][sub]))
            stats.append(dict(kind=k,phase=name,eligible_runs=num,ever_at_grid=entered,never_at_grid=num-entered,
                              windows=sum(sub),positive=sum(d['y'][sub]),lost=sum(d['lost'][sub])))
    write(OUT/(group+'_coverage.csv'),stats)
def diagnostics(group):
    d=load(group)
    p=dict(np.load(OUT/(group+'_task_y.npz')))
    pairs(group,d,p);transitions(group,d,p)
if __name__=='__main__':
    for g in sys.argv[1:]:diagnostics(g)

