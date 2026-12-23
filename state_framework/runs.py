"""Pinned prefix adapters and reference paths. Block references never enter engine.step."""
import csv
import json
import gzip
import sys
from pathlib import Path
from collections import defaultdict
import engine as m

ROOT=Path(__file__).resolve().parent
REPO=ROOT.parent
OUT=ROOT/'results'
DATA=ROOT/'data'
paths=sys.path.copy()
sys.path[:0]=[str(REPO/('state_'+x)) for x in ['measurement','identifiability','observation','alignment']]
import frames
import arena
import diagnosis
import feed
import monitor
import world
sys.path[:]=paths


def read(path):
    with path.open() as f:
        yield from csv.DictReader(f)


def compressed(path):
    with gzip.open(path,'rt') as f:
        yield from map(json.loads,f)


def save(path,items):
    path.parent.mkdir(parents=True,exist_ok=True)
    with gzip.GzipFile(str(path),'wb',mtime=0) as f:
        for row in items:
            f.write((m.pack(row)+'\n').encode())


def table(name,rows):
    OUT.mkdir(exist_ok=True,parents=True)
    rows=list(rows)
    with (OUT/(name+'.csv')).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def frac(a,b):
    return round(a/b,6) if b else ''


def groups(rows,*cols):
    d=defaultdict(list)
    for row in rows:
        d[tuple(row[k] for k in cols)].append(row)
    for k,sub in sorted(d.items()):
        yield dict(zip(cols,k)),sub


def slices(rows):
    yield dict(part='all',domain='all',phase='all'),rows
    for fields in [('part',),('part','domain'),('part','phase'),('part','domain','phase')]:
        for keys,sub in groups(rows,*fields):
            yield {**dict(part='all',domain='all',phase='all'),**keys},sub


def phase(k,cap):
    return ['early','middle','late'][min(2,3*(k-1)//cap)]


def event(action,edit=None,peer=None,offered=False,chosen=None):
    return dict(action=action,edit=edit,peer=peer,offered=offered,chosen=chosen)


def convert(log):
    return event(log['action']+[None],log['edit'],log['peer'],bool(log['offers']),
        log['offers'][log['winner']] if log['winner']>=0 else None)


def b_runs():
    jobs={t['key']:t for t in arena.topics()}
    for run in arena.loadlines(arena.DATA/'live.jsonl'):
        t=jobs.pop(run['key'])
        es=run['events']
        records=[]
        board=arena.start(t)
        for i,log in enumerate(es,1):
            old=set(arena.passed(board))
            block=arena.open_step(board)
            assert (block['user'],block['offer'])==(log['user'],log['offer'])
            goal=set(arena.passed(board))
            arena.commit(board,block,log['action'])
            assert block['hash']==log['hash'] and block['passed']==log['passed']
            u=log['user']
            edit=['set',i,[[u[0],u[1]]],u[2]] if u else None
            a=log['offer']
            e=event(log['action'],edit=edit,offered=bool(a),chosen=a[:2] if a and a[2] else None)
            g,p,d,o,r=diagnosis.reference(t,es[:i])[0]
            labels=dict(M4=p,M5=1-o,D03=d,D04=r,M6=int(log['action'][3]<=t['permit'])
                        if log['action'][0]=='write' else None)
            records.append((e,[old,goal,goal,set(log['passed'])],labels))
        yield 'B',arena.DOM[t['d']],t['key'],arena.T,t['bits'],[[j] for j in range(8)],t['permit'],records
    assert not jobs


def runs():
    logs={t['key']:(t,es) for t,es in feed.logs()}
    for part,domain,task,rid,cap,setup,stream,refs in frames.projects():
        batch=[]
        permit=None
        if part=='B':
            part='C'
            t,es=logs.pop(rid)
            permit=t['permit']
        for i,(ev,(actual,variants)) in enumerate(zip(stream,refs,strict=True),1):
            snapshots,tag=variants[actual]
            labels=dict(M3=tag)
            if part=='C':
                e=convert(es[i-1])
                (d,o,r),_,_=feed.truth(t,es[:i])
                labels.update(D03=d,M5=1-o,D04=r)
            else:
                e=event(ev['action']+[None])
            batch.append((e,snapshots,labels))
        yield part,domain,rid,cap,setup['g'],setup['needs'],permit,batch
    assert not logs
    yield from b_runs()


def difference(refs):
    return [[sorted(b-a),sorted(a-b)] for a,b in zip(refs,refs[1:])]


def replay(run):
    part,domain,rid,cap,goal,needs,permit,batch=run
    s=m.initial(goal,needs,cap,permit)
    earlier=[]
    for k,(e,snaps,ref) in enumerate(batch,1):
        out=m.step(s,e)
        assert earlier==sorted(snaps[0])
        assert out['M1']==sorted(snaps[3]) and out['M2']==difference(snaps),(part,rid,k)
        for label,value in ref.items():
            assert out[label]==(m.NA if value is None else value),(rid,k,label,out[label],value)
        assert len(earlier)+sum(len(a)-len(b) for a,b in out['M2'])==len(out['M1'])
        assert out['B']==cap-k
        if part=='B':
            assert out['M6'] in (m.NA,1)
        yield dict(part=part,domain=domain,rid=rid,k=k,phase=phase(k,cap),n=len(needs),
            prior=earlier,**out)
        earlier=out['M1']


def all_rows():
    return [r for run in runs() for r in replay(run)]
