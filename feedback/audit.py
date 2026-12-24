"""Verify goal history, event isolation, model proposals and exported products."""
from arena_fc import *
from tempfile import TemporaryDirectory
from pathlib import Path


def probability_choice(alias,key,task,k,purpose):
    h,q,n=SCORES(alias)[key]
    return c.rng('fc-choice',task,k,purpose).choices(range(5),[math.exp((v-max(q))/.85) for v in q])[0]


def validate(job,events,alias='qwen',checks=None):
    spec=job['spec']
    board=[None]*8
    req=graph(spec['d'])
    plan=[spec['bits'][:],0]
    initial={0:dict(enumerate(spec['bits']))}
    tape=schedule(job)
    saved={}
    calls=0
    times=ticks(job)
    assert len(events)==job['cap']
    for k,e in enumerate(events,1):
        edit,peer,choice,_,_goal=tape[k-1]
        assert k==e['k'] and peer==e['ev']['peer'] and edit==e['ev']['edit']
        if edit and edit[3]:
            op,tag,payload,_=edit
            saved.clear()
            if op=='set':
                initial[tag]=dict(payload)
            else:
                for j in payload: initial[tag].pop(j,None)
        goal=[initial[max(tag for tag in initial if j in initial[tag])][j] for j in range(8)]
        if peer:
            board[peer[1]]=peer[2]
            saved.pop(peer[1],None)
        if choice is not None:plan=choice
        assert goal==e['g']==_goal
        code=e['a']
        assert code in e['menu']
        if e['card']:
            draw=times[k-1]
            idx=probability_choice(alias,e['card'],spec['key'],draw,'base')
            if job.get('ordinary')=='redo' and calls<20:
                idx=probability_choice(alias,e['card'],spec['key'],draw,'retry')
            if job.get('ordinary')=='vote' and calls<10:
                votes=[idx]+[probability_choice(alias,e['card'],spec['key'],draw,v) for v in ('retry','third')]
                idx=Counter(votes).most_common(1)[0][0]
            calls+=1
            assert idx==(4 if e['proposed'][0]=='prepare' else e['proposed'][2])
        else:
            assert e['proposed'][0]=='inspect'
        op,j,b,lane=e['ev']['action']
        if code=='C':assert e['ev']['action']==e['proposed']
        if code in 'FGT':
            idx=probability_choice(alias,e['extra'],spec['key'],k,'retry')
            assert idx==(4 if op=='prepare' else b)
        if code=='P':
            assert plan!=[goal,0] and op=='inspect'
            plan=[goal,0]
        if code=='B':assert b==saved[j]==goal[j]
        if code=='D':assert j!=e['j'] and sum(j in r for r in req)>1 and board[j]!=goal[j]
        if code in 'BLD':assert op=='write' and b==goal[j]
        if code=='O':assert op=='prepare' and b==goal[j]
        if op=='write':
            assert lane==0 and b in range(4)
            if board[j]==goal[j] and b!=goal[j]:saved[j]=board[j]
            if b==goal[j]:saved.pop(j,None)
            board[j]=b
        assert plan==e['plan'] and board==e['x']
        good=set(c.passed(spec,[-1 if v is None else v for v in board],goal))
        assert [i for i,r in enumerate(req) if good.issuperset(r)]==e['ok']
        assert e['state'][4]!=0
    return outcome(events)


def same(out,build):
    with TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        build(tmp)
        for f in tmp.iterdir():
            assert (out/f.name).read_bytes()==f.read_bytes(),f.name
    print('independent rebuild identical',out.name,flush=True)


def verify28():
    import effect28
    out=ROOT/'r28'
    pool={j['spec']['key']:j for j in jobs(28,32)}
    records=list(load(out,'branches'))
    trunk={z['task']:z['events'] for z in records if z['route']=='base'}
    branches={(z['task'],z['k'],z['route']):z['events'] for z in records if 'k' in z}
    assert len(trunk)==96
    scores=read(out,'points')
    assert len(scores)==96*3*9
    for key,item in trunk.items():
        validate(pool[key],item)
    for v in scores:
        name,k,arm=v['task'],int(v['k']),v['actual']
        base=trunk[name]
        assert int(v['legal'])==int(v['arm'] in base[k-1]['menu'])
        test=base
        if arm!='C':
            test=base[:k-1]+branches.pop((name,k,arm))
            assert test[k-1]['proposed']==base[k-1]['proposed']
            validate(pool[name],test)
            assert sum(e['a']!='C' for e in test)==1
        delta=outcome(test)[0]-outcome(base)[0]-COST[arm]-(CHECK+STATE if v['arm']!='C' else 0)
        assert abs(delta-float(v['gain']))<1e-8
    assert not branches
    print('checked R28',len(scores),len(records))
    same(out,effect28.main)


if __name__=='__main__':
    verify28()
