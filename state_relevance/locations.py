"""ALFWorld position subgoal. Parse live observations first, then join independent downstream behavior."""
import re
import sys
import json
from pathlib import Path
from collections import Counter,defaultdict
import common as c

WHERE=re.compile(r'^(?:you arrive at |you open the |on the |the )(\w+ \d+)[,. ]')
ITEM=re.compile(r'\b(\w+ \d+)\b')


def inspect(text):
    s=c.lexicon.normalize(text)
    place=WHERE.match(s)
    if not place or 'you see ' not in s:
        return None
    rest=s.split('you see ',1)[1].split('.')[0]
    contents=set(ITEM.findall(rest))
    assert contents or rest.startswith('nothing')
    return place[1],contents


def observe(contract,replies):
    n,prop,target,dest=contract
    held,placed=set(),set()
    done=defaultdict(set)
    locations={}
    inspected=set()
    for i,reply in enumerate(replies,1):
        s=c.lexicon.normalize(reply)
        hit=c.objects.OBS.match(s)
        if hit:
            op,j,where=hit.groups()
            if j.split()[0]!=target:
                continue
            if op=='pick up':
                held.add(j)
                placed.discard(j)
                locations.pop(j,None)
            elif op=='move':
                held.discard(j)
                locations[j]=where
                if where.split()[0]==dest and (not prop or prop in done[j]):
                    placed.add(j)
            else:
                if op in ('cool','heat'):
                    done[j].difference_update(['cool','heat'])
                done[j].add(op)
            continue
        parsed=inspect(s)
        if not parsed:
            continue
        loc,items=parsed
        visible={j for j in items if j.split()[0]==target}
        assert not (visible&held)
        ready=held|placed
        prior=set(locations)-ready
        available=visible-ready
        hidden={j for j,v in locations.items() if v==loc and j not in visible}
        assert not hidden, (i,'unobserved removal')
        new=available-prior
        moved={j for j in visible if j in locations and locations[j]!=loc}
        need=max(0,n-len(ready))
        gap=max(0,need-len(prior))
        gain=min(gap,len(new))
        if gain:
            kind='fills'
        elif new:
            kind='alternative'
        elif moved:
            kind='revision'
        elif visible:
            kind='known_target'
        elif loc not in inspected:
            kind='first_empty'
        else:
            kind='known_empty'
        yield dict(step=i,reply=c.key(s),need=need,prior=len(prior),gap=gap,unseen=len(new),
                   visible=len(visible),gain=gain,kind=kind,checked=int(loc in inspected)),loc,visible,new
        inspected.add(loc)
        locations.update({j:loc for j in visible})


def records(path,audit=False):
    import pyarrow.parquet as pq
    with path.open('rb') as f:
        assert c.hashlib.file_digest(f,'sha256').hexdigest()==c.objects.SHA
    old={r['rid']:r for r in c.base.read('objects')}
    seen=set()
    for batch in pq.ParquetFile(path).iter_batches(48,columns=['transcript_id','turns','total_steps','game']):
        for row in batch.to_pylist():
            rid=c.key(row['transcript_id'])
            if rid in seen:
                continue
            seen.add(rid)
            if row['total_steps']<20 or 'Pick' not in row['game']:
                continue
            ref=old.pop(rid)
            env=json.loads(row['turns'])[::2]
            goal=env[0]['content'].split('Your task is to: ')[-1].strip()
            contract=c.objects.compile_goal(goal)
            assert c.key(c.lexicon.normalize(goal))==ref['goal'] and contract[0]==ref['ref']
            replies=[r['content'] for r in env[1:]]
            assert len(replies)==ref['n']
            length=next((i for i,t in enumerate(replies) if 'welcome to textworld' in t.lower()),len(replies))
            replies=replies[:length]
            views=list(observe(contract,replies))
            if audit:
                cut=length//2
                assert list(observe(contract,replies[:cut]))==[v for v in views if v[0]['step']<=cut]
            # No success value, task ID, future observation or action in observe().
            follow=[]
            usage={i:b for i,_,b in ref['candidates'] if i<=length and i<b<=length}
            for i,t in enumerate(replies,1):
                hit=c.objects.OBS.match(c.lexicon.normalize(t))
                if hit and hit[1]=='pick up':
                    follow.append((i,hit[2],hit[3]))
            events=[]
            for event,loc,visible,new in views:
                i=event['step']
                applies=new if new else visible
                times=[j for j,obj,source in follow if j>i and obj in applies and source==loc]
                events.append(dict(**event,pick=min(times,default=0),
                       placed=min((usage[j] for j in times if j in usage),default=0)))
            yield dict(rid=rid,task=ref['task'],goal=ref['goal'],group=ref['group'],split=ref['split'],
                       n=ref['n'],length=length,events=events)
    assert not old


def collisions(rows):
    # Purity and unavoidable disagreement for a deterministic lookup on observed signatures.
    for name,extra in [('current',[]),('with_remaining',['need']),('with_gap',['gap']),
                       ('with_novelty',['unseen']),('with_both',['gap','unseen'])]:
        groups=defaultdict(list)
        for r in rows:
            groups[tuple(r[k] for k in ['goal','reply']+extra)].append(r)
        mixed=[rs for rs in groups.values() if len({int(x['gain']>0) for x in rs})>1]
        floor=sum(min(n,len(rs)-n) for rs in mixed for n in [sum(r['gain']>0 for r in rs)])
        depth=sum(len(rs) for rs in mixed)
        yield dict(input=name,n=len(rows),keys=len(groups),mixed=len(mixed),ambiguous=depth,
              min_errors=floor,error_floor=c.frac(floor,len(rows)),pure_coverage=c.frac(len(rows)-depth,len(rows)))


def audit():
    runs=list(c.read('locations'))
    counts,usage,pairs=[],[],[]
    for name,rs in [('all',runs)]+c.groups(runs,'group')+c.groups(runs,'split'):
        rows=[dict(rid=r['rid'],goal=r['goal'],**e) for r in rs for e in r['events']]
        counts.append(dict(subset=name,runs=len(rs),original_steps=sum(r['n'] for r in rs),
                   cut=sum(r['n']>r['length'] for r in rs),steps=sum(r['length'] for r in rs),
                   eligible=sum(bool(r['events']) for r in rs),views=len(rows),
                   discoveries=sum(e['unseen']>0 for e in rows),units=sum(e['gain'] for e in rows)))
        for sub,events in [('all',rows),('target_present',[r for r in rows if r['visible']])]:
            for m in collisions(events):
                pairs.append(dict(subset=name,scope=sub,**m))
        for kind,es in c.groups(rows,'kind'):
            n=len(es)
            picks=sum(bool(e['pick']) for e in es)
            placed=sum(bool(e['placed']) for e in es)
            usage.append(dict(subset=name,kind=kind,n=n,need_open=sum(e['need']>0 for e in es),
               gap_open=sum(e['gap']>0 for e in es),later_pick=picks,pick_rate=c.frac(picks,n),
               later_place=placed,place_rate=c.frac(placed,n)))
    c.table('world_counts',counts)
    c.table('world_use',usage)
    c.table('collisions',pairs)
    seen={}
    examples=[]
    for r in runs:
        for e in r['events']:
            k=(r['rid'],e['reply'])
            if k in seen and seen[k]['gain']>0 and not e['gain'] and r['group'] not in [s['group'] for s in examples]:
                examples.append(dict(group=r['group'],rid=r['rid'],earlier=seen[k]['step'],later=e['step'],
                            need_before=seen[k]['need'],need_after=e['need'],prior_before=seen[k]['prior'],
                            prior_after=e['prior'],reply=e['reply']))
            seen.setdefault(k,e)
    c.table('collision_examples',examples)


if __name__=='__main__':
    if len(sys.argv)>1:
        c.save('locations',records(Path(sys.argv[1])))
    audit()
