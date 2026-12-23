"""Concurrent readouts, observational collisions and controlled counterexamples."""
import sys
from collections import Counter,defaultdict
import runs as r
from runs import m,monitor,world

sys.path.insert(0,str(r.REPO/'state_alignment'))
import cases
sys.path.pop(0)


def flags(z):
    changes=z['M2']
    add=any(a for a,b in changes)
    loss=any(b for a,b in changes)
    gain=bool(changes[2][0])
    f=len(z['D15'])
    return dict(progress=gain,prep=z['M3']=='prep',none=z['M3']=='none',
        harm=z['M3']=='harm',unknown=z['M3']==m.U,loss=loss,own_loss=bool(changes[2][1]),
        peer_loss=bool(changes[1][1]),goal_loss=bool(changes[0][1]),opposed=add and loss,
        hidden_change=bool((add or loss) and len(z['prior'])==len(z['M1'])),
        same_end=bool((add or loss) and z['prior']==z['M1']),
        wrong=z['filled']>0 and f>0,more_faults=f>len(z['oldbad']),multiple=f>=2,
        increase_while_gain=gain and f>len(z['oldbad']),
        lost_from_peak=z['D02']>0,drift=z['D03']==1,replan=z['D04']==1,
        deviation=z['M4']==0,plan_bad=z['M5']==0,violation=z['M6']==0,
        gain_deviates=gain and z['M4']==0,adhere_bad=z['M4']==1 and z['M5']==0,
        gain_bad=gain and z['M5']==0,replan_drift=z['D04']==1 and z['D03']==1,
        stall=z['D05'][0]>=5,stall_prep=z['D05'][0]>=5 and z['M3']=='prep',
        cycle=z['D06']>0,period2=z['D06']>=2,stall_cycle=z['D05'][0]>=5 and z['D06']>0)


def outcome(rows):
    for key,rs in r.slices(rows):
        counts=Counter()
        for z in rs:
            counts.update({k:int(q) for k,q in flags(z).items()})
        yield dict(**key,runs=len({(x['part'],x['rid']) for x in rs}),n=len(rs),**counts)


def coverage(rows):
    for key,rs in r.slices(rows):
        for name in m.FIELDS:
            n=sum(x[name]!=m.NA for x in rs)
            u=sum(x[name]==m.U or (name=='D05' and m.U in x[name]) for x in rs)
            yield dict(**key,field=name,n=len(rs),applicable=n,known=n-u,unknown=u,
                       known_rate=r.frac(n-u,n),not_applicable=len(rs)-n)


def project(z):
    orig=flags(z)
    return dict(**z,count=len(z['M1']),previous=len(z['prior']),net=len(z['M1'])-len(z['prior']),
          stock=len(z['D15']),added=orig['progress'],loss=orig['loss'],gross=orig['opposed'],
          changed=any(x for pair in z['M2'] for x in pair),plan_gap=z['M5']==0,
          stall=orig['stall'],loop=orig['cycle'],up=orig['more_faults'],
          progress_tag=z['M3']=='gain',own_gain=bool(z['M2'][2][0]))


def collisions(rows):
    # Same denominator and mechanism. Never key on task IDs, time, or future outcomes.
    tests=[('count','M1'),('count','stock'),('M1','stock'),('M1+filled','stock'),
          ('M1','D15'),('M1+filled','D15'),('M1','M2'),('prior+M1','M2'),
          ('previous+count','net'),('net','loss'),('net','changed'),('net','gross'),
          ('M2','own_gain'),('M2','M3'),('M2','progress_tag'),('M3','own_gain'),
          ('M2','up'),('stock','up'),('D15','up'),('M1','D02'),
          ('M1+M2','stall'),('stall','loop'),('M1+M2+M3','loop'),
          ('M3','M4'),('M4','own_gain'),('M4','M5'),('M5','M4'),
          ('M3+M4+M5','D03'),('M2+M3+M4+M5','D04'),('M1+M2+M3+M4+M5','B')]
    compact=['M1','M2','M3','M4','M5','M6','B','D15']
    for key,rs in r.groups([project(z) for z in rows],'part'):
        common=[k for k in compact if key['part']!='A' or k not in ('M4','M5','M6')]
        drops=[('+'.join(k for k in common if k!=q),q) for q in common]
        for names,query in tests+drops:
            cols=names.split('+')
            group=defaultdict(Counter)
            for z in rs:
                if any(z[k] in (m.NA,m.U) for k in cols+[query]):
                    continue
                group[m.pack([z['domain'],z['n']]+[z[k] for k in cols])][m.pack(z[query])]+=1
            if not group:
                continue
            sizes=[sum(v.values()) for v in group.values()]
            n=sum(sizes)
            ambiguous=sum(sum(v.values()) for v in group.values() if len(v)>1)
            miss=sum(sum(v.values())-max(v.values()) for v in group.values())
            yield dict(**key,design='drop' if (names,query) in drops else 'projection',
                inputs=names,query=query,n=n,keys=len(group),
                repeated=sum(i for i in sizes if i>1),ambiguous=ambiguous,min_errors=miss,floor=r.frac(miss,n))


def stress():
    # Every paired contrast uses its own specified endpoint, never a scenario ID as input.
    tests=[]
    for rec in world.loadlines(r.REPO/'state_alignment/data/cases.jsonl'):
        t,es=rec['task'],rec['events']
        s,z=monitor.replay(t,es,rec['limit'])
        _,cheap=monitor.replay(t,es,rec['limit'],True)
        assert monitor.vector(z)==rec['truth']
        idx=rec['case']-1
        tests.append(dict(test=cases.NAMES[idx],task=t['key'],truth=rec['pos'],
             detected=z['flags'][idx],weak=cheap['flags'][idx],G=z['G'],M4=z['P'],
             M6=z['C'],passed=z['good'],loss=z['lost'],net=z['delta']))
    assert len(tests)==1152
    r.table('cards',tests)
    out=[]
    for k,rs in r.groups(tests,'test'):
        for method in ['detected','weak']:
            out.append(dict(**k,method=method,n=len(rs),positives=sum(x['truth'] for x in rs),
                 miss=sum(x['truth'] and not x[method] for x in rs),
                 false_positive=sum(not x['truth'] and x[method] for x in rs)))
    r.table('card_summary',out)
    # Recheck the independent information available on the two alternating source probes.
    seq=[[1,2,3,4],[1,2,1,2]]
    for i,src in enumerate(seq):
        assert int(m.period(src)>0)==i


def aggregate():
    rows=r.all_rows()
    assert len(rows)==11143
    r.save(r.DATA/'closed.jsonl.gz',rows)
    r.table('state_counts',outcome(rows))
    rates=[]
    for tags,sub in r.groups(rows,'part','rid'):
        values=list(map(flags,sub))
        rates.append(dict(**tags,domain=sub[0]['domain'],steps=len(sub),
               **{name:sum(int(v[name]) for v in values) for name in values[0]}))
    r.table('per_run',rates)
    r.table('availability',coverage(rows))
    r.table('collisions',collisions(rows))
    stress()
    return rows


if __name__=='__main__':
    aggregate()
