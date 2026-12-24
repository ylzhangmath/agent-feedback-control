"""Recover original checkpoints, schedule one override and continue each distinct state in isolation."""
import copy
from time import perf_counter_ns
from arena24 import *
from controller import Monitor,proposal,options,Cut,schedule


def observer(w):
    return Monitor(w.kind,w.limit,[(n,pars) for n,pars,*_ in w.nodes],w.marks)


def trace(w,events,timing=None):
    """Incoming log is a stream. At cut t the proposal is available but its receipt is not."""
    monitor=observer(w)
    seq=[]
    for i,row in enumerate(events):
        assert not done(w) and row[3]==row[4] and row[0]==a.sha(w.prompt())
        if i:
            begin=perf_counter_ns()
            s,q,z=monitor.read(*events[i-1][5:7])
            tick=perf_counter_ns()
            card=w.prompt()
            j,h=proposal(card)
            if timing is not None:
                timing.append([(tick-begin)/1000,(perf_counter_ns()-tick)/1000])
            action=options(card)[row[3]].split(' ')[0]
            seq.append(Cut(i,w.limit,s,q,row[3],j,h,action,len(z['M1']),w.limit-i-s))
        restore(w,row)
    assert done(w)
    return seq


def check22():
    # Recheck the binary receipt encoding against all R22 A predictions in the budget risk set.
    ref={(v['rid'],v['k']):v['scores']['joint'] for v in r.compressed(src.OUT/'scores.jsonl.gz')
         if v['p']=='A' and v['e']=='budget'}
    work=dict(src.jobs('A'))
    for row in r.compressed(src.OUT/'scores.jsonl.gz'):
        if row['p']=='A':
            assert row['rid'] in work
    for line in (src.DATA/'A.jsonl').read_text().splitlines():
        v=json.loads(line)
        w=work.pop(v['key'])
        mon=observer(w)
        for j,old in enumerate(v['events'][:-1],1):
            out=advance(w,(old[2],old[1]))
            assert out[3]==old[3] and out[6:]==old[5:]
            s,q,z=mon.read(out[5],out[6])
            if s>=0:
                assert abs(ref.pop((w.key,j))-q)<1e-6
    assert not ref and not work


def independent(w,events,t,j):
    for row in events[:t]:
        restore(w,row)
    other=copy.deepcopy(w)
    assert w.values is not other.values and w.notes is not other.notes
    assert w.snapshot()==other.snapshot() and w.prompt()==other.prompt()
    card=other.prompt()
    original=events[t]
    assert a.sha(card)==original[0]
    assert j in proposal(card) and j!=original[3] and not done(other)
    first=advance(other,(original[2],original[1]),j)
    assert first[:4]==original[:4] and first[4]==j
    assert first[5]==options(card)[j]
    assert first[6] in ('accepted','noted','unchanged')
    assert w.prompt()==card
    return other,[first]


def generate(path):
    check22()
    trunk={v['key']:v['events'] for v in lines('trunk')}
    assert len(trunk)==72
    infer=load(path)
    known={}
    def register(row):
        x=(row[2],row[1])
        if row[0] in known:
            assert known[row[0]]==x
        known[row[0]]=x
    finished=set()
    for row in lines('branches'):
        finished.add((row['key'],row['cut'],row['index']))
        for event in row['events']:
            register(event)
    queue=[]
    for w in jobs():
        es=trunk[w.key]
        for event in es:
            register(event)
        plans=schedule(trace(w,es))
        for t,j in sorted(set(plans.values())):
            key=(w.key,t,j)
            if key in finished:
                continue
            fresh=a.Workspace(w.kind,int(w.key.split('-')[-1]),0)
            state,events=independent(fresh,es,t,j)
            queue.append((key,state,events))
    total=len(queue)
    print('distinct branches',total,'to execute',flush=True)
    start=monotonic()
    new=reads=0
    with (DATA/'branches.jsonl').open('a') as f:
        def close_finished():
            left=[]
            for key,w,es in queue:
                if done(w):
                    save(f,dict(key=key[0],cut=key[1],index=key[2],events=es))
                else:
                    left.append((key,w,es))
            return left
        queue=close_finished()
        loops=0
        while queue:
            pending={}
            batch=[]
            for item in queue:
                _,w,_=item
                card=w.prompt()
                h=a.sha(card)
                if h not in known:
                    pending[h]=card
                batch.append((item,h))
                if len(pending)>=8:
                    break
            if pending:
                known.update(zip(pending,infer(list(pending.values())),strict=True))
                new+=len(pending)
            for ((_,w,es),h) in batch:
                es.append(advance(w,known[h]))
                reads+=1
            queue=close_finished()
            loops+=1
            if loops%32==0 or not queue:
                print('branches left',len(queue),'model calls',new,'decisions',reads,
                      'sec',round(monotonic()-start,1),flush=True)


if __name__=='__main__':
    generate(Path(sys.argv[1]))
