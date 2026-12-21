"""Independent alignment checks, replay of causal feature construction and fitted results."""
from features import prefix,compact,update,duration
from followup import *
from collections import Counter
def validate(group):
    d=load(group)
    q=dict(np.load(OUT/(group+'_task_y.npz')))
    i=0;counts=Counter();y=d['y']
    assert (d['step']%10==0).all() and (d['step']+10<=d['budget']).all()
    for src in (FILES if group=='public' else [group]):
        for row in stream(src):
            n=len(row['events']);m=None;age=None
            counts['runs']+=1;counts['steps']+=n
            if 'passed' in row:counts['success']+=row['passed']
            counts['at_cap']+=int(n==row['cap'])
            counts['early']+=int(n<=10)
            counts['risk_runs']+=int(n>10)
            for t,e in enumerate(row['events'],1):
                m=update(m,e)
                age=duration(age,e[4])
                if t%10 or t>=n:continue
                assert d['rid'][i]==row['rid'] and d['step'][i]==t and d['task'][i]==row['task']
                end=min(n,t+10)
                if group=='public':
                    wanted=row['events'][end-1][4]>e[4]
                else:
                    left,right=[set(row['marks'][j-1]) for j in [t,end]]
                    inc=bool(right-left) and not left-right
                    assert d['new'][i]==inc and d['lost'][i]==bool(left-right)
                    wanted=inc if end<n else row['passed']
                assert y[i]==wanted
                assert np.array_equal(np.array(m[-1],'f'),d['M'][i])
                assert d['G'][i,3]==np.float32(age[1]/10)
                if i%97==0 or group!='public':
                    # No future suffix, labels, terminal event or milestone IDs in input.
                    cut={k:row[k] for k in ['rid','cap','react','init'] if k in row}
                    cut.update(events=row['events'][:t])
                    if 'snaps' in row:cut['snaps']=row['snaps'][:t//10]
                    phase,blocks=prefix(cut,t,m)
                    assert phase==d['phase'][i] and compact(cut['events'])==m[-1]
                    for k,v in blocks.items():assert np.array_equal(d[k][i],np.array(v,'f')),k
                    counts['truncated']+=1
                i+=1
    assert len(y)==i
    counts['prefixes']=i
    counts['tasks']=len(set(d['task']));counts['executor_ids']=len(set(d['agent']))
    counts['positive']=int(y.sum());counts['loss']=int(d['lost'].sum())
    counts['short_or_terminal']=int(d['end'].sum())
    counts['label_differences']=int(sum(d['y']!=d['new']))
    counts['risk_at_90']=int(sum(d['step']==90))
    if group!='pilot':assert set(d['task']).isdisjoint(set(load('pilot')['task']))
    for mode,target in [('task','y')]+([] if group=='pilot' else [('family','y'),('agent','y') if group=='public' else ('task','new')]):
        p=dict(np.load(OUT/(group+'_'+mode+'_'+target+'.npz')))
        f=p.pop('folds')
        source=d[{'task':'task','family':'kind','agent':'agent'}[mode]]
        assert len(set(zip(source,f)))==len(set(source)) and np.array_equal(f,split(d,mode))
        assert all(len(a)==i and (a>=0).all() and (a<=1).all() for a in p.values())
        w=weights(d,np.arange(len(y)))
        for row in csv.DictReader(open(OUT/(group+'_metrics.csv'))):
            if row['target']!=target or row['split']!=mode or row['section']!='all':continue
            score=w@((p[row['model']]-d[target])**2)
            assert abs(score-float(row['brier']))<1e-10
    for row in csv.DictReader(open(OUT/(group+'_task_y_selection.csv'))):
        key=row['choice'];pick=row['selected']
        if key.startswith('no'):assert key[-1] not in pick
        if key=='cheap':assert len(pick)<=2
        sub=q['folds']==int(row['fold'])
        assert np.array_equal(q[key][sub],q[pick][sub])
    for row in csv.DictReader(open(OUT/(group+'_contrasts.csv'))):
        assert abs(float(row['delta'])-float(row['brier_left'])+float(row['brier_right']))<1e-9
    print(group,counts,flush=True)
    (OUT/(group+'_verified.json')).write_text(json.dumps(counts,indent=2)+'\n')
if __name__=='__main__':
    for group in sys.argv[1:]:validate(group)

