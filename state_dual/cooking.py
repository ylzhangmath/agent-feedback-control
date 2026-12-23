"""Recipe evidence from environment replies only. Outcomes joined from the archived score stream."""
import hashlib
import json
import re
import sys
from pathlib import Path
import numpy as np
import shared as io

TW=io.REPO/'state_trajectory'
sys.path.insert(0,str(TW))
import sources
sys.path.pop(0)
BANNER=re.compile(r'your score|\*{2,}|you (?:win|won|lost)',re.I)
RECIPE=re.compile(r'Ingredients:\s*(.*?)\s*Directions:\s*(.*?prepare meal)\b',re.S|re.I)


def observations(texts):
    known=set()
    for text in texts:
        reply=BANNER.split(text,1)[0]
        m=RECIPE.search(reply)
        if not m:
            assert 'Ingredients:' not in reply
            yield [0,0]
            continue
        items,directions=[tuple(' '.join(s.lower().split()) for s in group.splitlines() if s.strip())
                          for group in m.groups()]
        key=(tuple(sorted(items)),directions)
        assert items and directions
        yield [2 if key in known else 1,len(items)]
        known.add(key)


def inputs(path, audit=False):
    import pyarrow.parquet as pq
    sources.verify(path)
    cols=['game','transcript_id','seed','turns','total_steps','max_score']
    seen=set()
    for batch in pq.ParquetFile(path).iter_batches(32,columns=cols):
        for r in batch.to_pylist():
            rid=hashlib.sha256(io.dump(r['transcript_id']).encode()).hexdigest()[:20]
            if rid in seen:
                continue
            seen.add(rid)
            n=r['total_steps']
            if not (n>=20 and r['game'].startswith('TWCookingLevel')):
                continue
            z=json.loads(r['turns'])
            assert len(z)==2*n+1
            env=z[::2]
            assert all(m['role']=='environment' for m in env)
            texts=[m['content'] for m in env]
            obs=list(observations(texts))
            assert obs[0]==[0,0]
            if audit:
                cut=1+n//2
                assert list(observations(texts[:cut]))==obs[:cut]
            yield dict(rid=rid,game=r['game'],seed=r['seed'],maximum=r['max_score'],
                       ends=[i for i,s in enumerate(texts) if re.search(r'\*\*\* (?:You lost!|The End) \*\*\*',s,re.I)],
                       initial=env[0]['score_at_step'],scores=[m['score_at_step'] for m in env[1:]],
                       reads=[[i,*o] for i,o in enumerate(obs) if o[0]])


def join():
    frozen={r['rid']:r for r in io.read('textworld',TW/'data')
            if r['task'].startswith('TWCookingLevel') and len(r['events'])>=20}
    for r in io.read('cooking'):
        old=frozen.pop(r['rid'])
        assert (r['game'],r['seed'])==(old['task'],old['seed'])
        assert r['scores']==[e[4] for e in old['events']]
        assert all(a<=b or i in r['ends'] for i,(a,b) in enumerate(zip(r['scores'],r['scores'][1:]),1))
        assert r['initial']==0 and old['cap']==100
        yield r
    assert not frozen


def outcomes(r,h,scope):
    s=[r['initial']]+r['scores']
    if scope=='first_game' and r['ends']:
        s=s[:r['ends'][0]+1]
    for i,code,nitems in r['reads']:
        if i>=len(s):
            break
        future=s[i+1:i+1+h]
        eligible=s[i]==s[i-1] and (len(future)==h or r['maximum'] in future)
        yield dict(scope=scope,h=h,rid=r['rid'],cluster=r['game']+'-'+str(r['seed']),
                   step=i,phase=3*(i-1)//100,items=nitems,score=s[i],delta=s[i]-s[i-1],
                   read='first' if code==1 else 'repeat',eligible=int(eligible),
                   rise=int(max(future,default=s[i])>s[i]) if eligible else '')


def between(rs):
    # Greedy nearest-step matching across distinct runs. Never select on the outcome.
    a=[r for r in rs if r['read']=='first']
    b=[r for r in rs if r['read']=='repeat']
    candidates=[]
    for x in a:
        for y in b:
            d=abs(x['step']-y['step'])
            if d<=5 and x['rid']!=y['rid'] and (x['phase'],x['score'])==(y['phase'],y['score']):
                candidates.append((d,x['rid'],y['rid'],y['step'],x,y))
    used=set()
    for _,u,v,_,x,y in sorted(candidates):
        if u not in used and v not in used:
            used.update([u,v])
            yield [x['rise'],1,y['rise'],1]


def estimate(scope,h,design,rows):
    # Each entry is one cluster contribution [first rises, n, repeat rises, n].
    values=[]
    for _,rs in io.groups(rows,'cluster'):
        if design=='events':
            a=[r['rise'] for r in rs if r['read']=='first']
            b=[r['rise'] for r in rs if r['read']=='repeat']
            values.append([sum(a),len(a),sum(b),len(b)])
        elif design=='other_run':
            pairs=list(between(rs))
            if pairs:
                values.append(np.sum(pairs,axis=0))
        else:
            pairs=[]
            for _,sub in io.groups(rs,'rid'):
                first=[r for r in sub if r['read']=='first']
                again=[r for r in sub if r['read']=='repeat']
                if not first:
                    continue
                assert len(first)==1
                a=first[0]
                if design=='same_phase_score':
                    again=[r for r in again if (r['phase'],r['score'])==(a['phase'],a['score'])]
                if again:
                    b=again[0]
                    assert a['step']<b['step']
                    pairs.append([a['rise'],1,b['rise'],1])
            if pairs:
                values.append(np.sum(pairs,axis=0))
    n=len(values)
    w=np.random.default_rng(160016).multinomial(n,np.full(n,1/n),1000)
    x=np.vstack((np.sum(values,axis=0),w@values))
    assert min(x[:,1])>0 and min(x[:,3])>0
    a,b=x[:,0]/x[:,1],x[:,2]/x[:,3]
    lo,hi=np.percentile((a-b)[1:],[2.5,97.5])
    return dict(scope=scope,h=h,design=design,clusters=n,first_hit=int(x[0,0]),first_n=int(x[0,1]),
                repeat_hit=int(x[0,2]),repeat_n=int(x[0,3]),
                **{k:round(float(v),6) for k,v in zip(['first','repeat','diff','low','high'],
                  [a[0],b[0],a[0]-b[0],lo,hi])})


def audit():
    runs=list(join())
    totals=[]
    for game,rs in [('all',runs)]+io.groups(runs,'game'):
        totals.append(dict(game=game,runs=len(rs),steps=sum(len(r['scores']) for r in rs),
            clusters=len({(r['game'],r['seed']) for r in rs}),with_read=sum(bool(r['reads']) for r in rs),
            with_repeat=sum(len(r['reads'])>1 for r in rs),reads=sum(len(r['reads']) for r in rs),
            after_terminal=sum(bool(r['ends'] and r['ends'][0]<len(r['scores'])) for r in rs),
            gains=sum(sum(a<b for a,b in zip([r['initial']]+r['scores'],r['scores'])) for r in rs)))
    events,contrasts=[],[]
    for scope in ['transcript','first_game']:
        for h in [5,10]:
            rows=[o for r in runs for o in outcomes(r,h,scope)]
            events.extend(rows)
            for design in ['events','within_run','same_phase_score','other_run']:
                contrasts.append(estimate(scope,h,design,[r for r in rows if r['eligible']]))
    io.table('recipes',events)
    io.table('cooking_counts',totals)
    io.table('cooking_contrasts',contrasts)


if __name__=='__main__':
    if len(sys.argv)>1:
        io.save('cooking',inputs(Path(sys.argv[1])))
    audit()
