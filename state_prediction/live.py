"""Fresh held-out executions. The policy sees only a card. No user or remote tools."""
import json
import sys
from pathlib import Path
from time import monotonic

ROOT=Path(__file__).resolve().parent
REPO=ROOT.parent
DATA=ROOT/'data'
OUT=ROOT/'results'
sys.path.insert(0,str(REPO/'state_framework'))
import runs as r
from runs import m, arena as b
a=r.frames.work
c=r.frames.ver
PROMPT={'A':a.SYSTEM,'B':b.SYS,'C':c.SYS}


def jobs(p):
    if p=='A':
        for i in range(100,108):
            for kind in a.KINDS:
                w=a.Workspace(kind,i,0)
                yield w.key,w
    else:
        for d,domain in enumerate(c.DOM):
            for i in range(8):
                key=f'{domain}-r19-{p}-{i:02}'
                if p=='B':
                    gen=b.rng('r10-task',key)
                    t=dict(d=d,i=i,key=key,base=gen.randrange(15,45),bits=[gen.randrange(2) for _ in range(8)],
                           permit=b.rng('r10-permit',key).randrange(2))
                    yield key,b.start(t)
                else:
                    gen=c.rng('round11',key)
                    t=dict(d=d,key=key,bits=[gen.randrange(4) for _ in range(8)],permit=gen.randrange(2))
                    yield key,c.init(t)


def incoming(p,s):
    if p=='A':
        return s.prompt(),None
    if p=='B':
        ev=b.open_step(s)
        return b.prompt(s),ev
    ev=c.begin(s)
    return c.prompt(s,ev),ev


def act(p,s,txt,event,scores,tokens):
    assert len(scores)==5 and tokens>0
    if p=='A':
        idx=a.select(scores,a.rng('choose',s.key,s.run,s.t).random())
        choice=s.menu()[idx]
        receipt=s.step(choice)
        record=[a.sha(txt),tokens,scores,idx,list(choice),receipt,a.sha(s.snapshot())]
        return record,s.finished() or s.t==s.limit
    if p=='B':
        i=b.choice(s,scores)
        event.update(input=b.sha(txt),logits=scores,idx=i,tokens=tokens)
        b.commit(s,event,b.menu(s)[i])
        return event,len(s['events'])==b.T
    c.finish(s,event,scores,tokens,txt)
    return event,len(s['events'])==c.T


def read(p):
    path=DATA/(p+'.jsonl')
    if path.exists():
        with path.open() as f:
            yield from map(json.loads,f)


def generate(path):
    sys.path.insert(0,str(REPO/'state_alignment'))
    from inference import backend
    infer,meta=backend(path)
    DATA.mkdir(exist_ok=True)
    meta=dict(meta,prompts=PROMPT,temperature=.85,batch_limit=8)
    info=DATA/'policy.json'
    if info.exists():
        assert json.loads(info.read_text())==meta
    else:
        info.write_text(json.dumps(meta,indent=2,sort_keys=True)+'\n')
    start=monotonic()
    steps=0
    for p in 'BCA':
        prior={z['key'] for z in read(p)}
        queue=[(rid,s,[]) for rid,s in jobs(p) if rid not in prior]
        with (DATA/(p+'.jsonl')).open('a') as f:
            while queue:
                batch=queue[:8]
                openings=[incoming(p,s) for _,s,_ in batch]
                outputs=infer([o[0] for o in openings],PROMPT[p],5)
                done=set()
                for (key,s,es),(txt,event),(scores,tokens) in zip(batch,openings,outputs,strict=True):
                    z,last=act(p,s,txt,event,scores,tokens)
                    es.append(z)
                    steps+=1
                    if last:
                        f.write(m.pack(dict(key=key,events=es))+'\n')
                        f.flush()
                        done.add(key)
                queue=[j for j in queue if j[0] not in done]
                if done or steps%128==0:
                    print(p,'runs left',len(queue),'decisions',steps,'elapsed',round(monotonic()-start,1),flush=True)


if __name__=='__main__':
    generate(Path(sys.argv[1]))
