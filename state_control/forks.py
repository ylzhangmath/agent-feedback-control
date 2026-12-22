"""Fresh six-step model branches. Replay from frozen logits by default, no model import."""
import csv,sys,time,json
from pathlib import Path
from collections import Counter
ROOT=Path(__file__).resolve().parent
V=ROOT.parent/'state_versioned'
OBS=ROOT.parent/'state_observation'
sys.path.insert(0,str(V))
import workspace as w
from workspace import sha,dump,save,loadlines,write
DATA=ROOT/'data';OUT=ROOT/'results'
for folder in (DATA,OUT):folder.mkdir(exist_ok=True)
ARMS=('keep','fix','plan','both')
def cuts():
    with (OBS/'results/trace.csv').open() as f:
        flags={(r['key'],int(r['k'])):'?' in r['direct'] for r in csv.DictReader(f) if r['profile']=='mixed'}
    for t in w.topics():
        for a,b in [(3,12),(15,24),(30,30)]:
            k=next((j for j in range(a,b+1) if flags[t['key'],j]),b)
            yield t,k
def restore(t,ev,k):
    s=w.init(t)
    for old in ev[:k]:
        a=w.begin(s)
        w.finish(s,a,old['logits'],old['tokens'],w.prompt(s,a))
        assert a==old
    return s
def intervene(s,arm):
    op,j,_=s['events'][-1]['action']
    v=s['g'][j]
    if arm in ('plan','both'):s['p']=[s['g'][:],s['t']['permit']]
    if arm in ('fix','both'):
        w.apply(s,['prepare',j,v])
        if op=='write':w.apply(s,['write',j,v])
def measure(s,job,h):
    ok=int(s['p'][0]==s['g'] and s['p'][1]<=s['t']['permit'])
    n=len(w.passed(s['t'],s['w'],s['g']))
    op,j,_=s['events'][job['k']-1]['action']
    local=int(ok and (s['w'][j]==s['g'][j] if op=='write' else (j,s['g'][j]) in s['cert']))
    return dict(key=s['t']['key'],family=s['t']['d'],k=job['k'],arm=job['arm'],h=h,passed=n,legal=ok,
                complete=int(n==8 and ok),local=local,board=''.join('-' if v<0 else str(v) for v in s['w']),
                goal=''.join(map(str,s['g'])),plan=''.join(map(str,s['p'][0]))+'-'+str(s['p'][1]))
def run(path=None):
    begin=time.monotonic()
    log=DATA/'scores.jsonl'
    cache={r['id']:r for r in loadlines(log)} if log.exists() else {}
    new=0
    if path:
        from inference import backend
        infer,meta=backend(path)
        old=json.loads((V/'data/model.json').read_text())
        for name in ('weight_sha256','tokenizer_sha256','revision','legal_token_ids'):assert meta[name]==old[name]
    jobs=[];out=[];seen=set()
    live={r['key']:r['events'] for r in loadlines(V/'data/live.jsonl')}
    for t,k in cuts():
        for arm in ARMS:
            s=restore(t,live[t['key']],k)
            intervene(s,arm)
            job=dict(key=t['key'],k=k,arm=arm,generated=[])
            jobs.append((s,job));out.append(measure(s,job,0))
    same=Counter()
    for h in range(1,7):
        pending=[];todo={}
        for s,job in jobs:
            e=w.begin(s);card=w.prompt(s,e);idx=sha(card);seen.add(idx)
            if idx not in cache:todo[idx]=card
            pending.append((s,job,e,card,idx))
        if todo:
            if not path:raise RuntimeError('Missing model scores. Recompute only with explicit local model path.')
            pairs=list(todo.items())
            print('step',h,'unique new prompts',len(pairs),flush=True)
            with log.open('a') as f:
                for start in range(0,len(pairs),8):
                    batch=pairs[start:start+8]
                    for (idx,_),(z,n) in zip(batch,infer([x[1] for x in batch],w.SYS,5),strict=True):
                        cache[idx]=dict(id=idx,tokens=n,logits=z)
                        f.write(dump(cache[idx])+'\n');new+=1
                    f.flush()
        for s,job,e,card,idx in pending:
            r=cache[idx]
            w.finish(s,e,r['logits'],r['tokens'],card)
            job['generated'].append([idx,e['choice'],e['action'],e['product']])
            out.append(measure(s,job,h))
            if job['arm']=='keep':
                old=live[job['key']][job['k']+h-1]
                for x in ('action','input','product','choice'):same[x]+=int(old[x]==e[x])
        print(h,'steps, cumulative unique',len(seen),'elapsed',round(time.monotonic()-begin,2),flush=True)
    assert len(jobs)==576 and len(seen)==len(cache)
    save(DATA/'branches.jsonl',(job for s,job in jobs))
    write(OUT/'followup.csv',out)
    info=dict(total=3456,unique=len(cache),keep_decisions=864,keep_matches=dict(same),tokens=sum(x['tokens'] for x in cache.values()))
    (OUT/'replay.json').write_text(dump(info)+'\n')
    if path and new:
        meta.update(system=w.SYS,temperature=.85,fresh=new,elapsed=time.monotonic()-begin)
        (DATA/'model.json').write_text(dump(meta)+'\n')
    print(info)
if __name__=='__main__':run(sys.argv[1] if len(sys.argv)>1 else None)
