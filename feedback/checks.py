"""Cross-wave integrity and independent summaries from the individual ledgers."""
from arena_fc import *
from pathlib import Path
import re


def cohorts():
    identities=set()
    signatures=set()
    for wave,n in [(28,96),(30,72),(31,64),(32,96)]:
        if wave==28:
            items=jobs(28,32)
        else:
            tasks={}
            for record in load(ROOT/f'r{wave}','traces'):
                job=record['job']
                if job['cap']==36:
                    tasks[job['spec']['key']]=job
            items=list(tasks.values())
        assert len(items)==n
        for job in items:
            s=job['spec']
            identity=c.sha([s['d'],s['bits']])
            signature=c.sha([s['d'],s['bits'],s['permit'],schedule(job)])
            assert identity not in identities and signature not in signatures
            identities.add(identity)
            signatures.add(signature)
    print('distinct starting domain/goals, distinct tapes',len(identities))


def final_scores():
    folder=ROOT/'r32'
    rows=read(folder,'runs')
    panel=defaultdict(dict)
    for e in rows:
        k=e['task'],e['model']
        assert e['name'] not in panel[k]
        panel[k][e['name']]=e
    assert len(panel)==192 and all(len(t)==15 for t in panel.values())
    assert sum(int(z['steps']) for z in rows)==119040
    for v in read(folder,'tests'):
        values=defaultdict(list)
        raw=[]
        for (task,model),data in panel.items():
            a,b=data[v['a']],data[v['b']]
            dy=int(a['y'])-int(b['y'])
            raw.append(dy)
            values[task].append(dy-float(a['expense'])+float(b['expense']))
        assert len(values)==96 and all(len(q)==2 for q in values.values())
        assert (raw.count(1),raw.count(-1))==(int(v['wins']),int(v['hurt']))
        assert abs(sum(raw)/192-float(v['y_delta']))<1.e-8
        diff=np.array([sum(x)/2 for x in values.values()])
        rng=np.random.default_rng(31032)
        low,high=np.percentile(rng.choice(diff,(5000,96)).mean(axis=1),[2.5,97.5])
        assert np.allclose([diff.mean(),low,high],[float(v['net_'+k]) for k in ['delta','lo','hi']],
                           atol=1.e-8,rtol=0)
        assert int(v['net_support'])==int(diff.mean()>=.01 and low>0 and (diff>1.e-9).sum()>=5)
    print('recomputed 96 paired clusters, all registered contrasts')


def documents():
    files=[*ROOT.rglob('*.md'),REPO/'README.md']
    for f in files:
        for path in re.findall(r'\]\(([^)]+)\)',f.read_text()):
            if path.startswith(('http','#','mailto:')):continue
            file=f.parent/path.split('#')[0]
            assert file.exists(),(f,path)
    print('local links OK',len(files))


if __name__=='__main__':
    cohorts()
    final_scores()
    documents()
