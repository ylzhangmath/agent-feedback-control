"""Versioned workspaces. The policy only sees its current board, never future schedules or labels."""
from pathlib import Path
import sys,time,math,json
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent/'state_alignment'))
from world import sha,dump,rng,write,save,loadlines,DOM
DATA=ROOT/'data';OUT=ROOT/'results'
for path in (DATA,OUT):path.mkdir(exist_ok=True)
T=36
UNIT=['program','report','booking','migration']
FIELDS=[('round','missing'),('summary','year'),('room','slot'),('release','rollback')]
LEVELS=[[['floor','ceil','nearest','trunc'],['zero','one','error','skip']],
 [['net','total','mean','max'],['2022','2023','2024','2025']],
 [['north','south','east','west'],['9am','11am','2pm','4pm']],
 [['stable','beta','canary','lab'],['v1','v2','v3','v4']]]
def topics():
    for d,dom in enumerate(DOM):
        for i in range(12):
            key=dom+f'{i:02}'
            r=rng('round11',key)
            yield dict(key=key,d=d,bits=[r.randrange(4) for _ in range(8)],permit=r.randrange(2))
def material(d,j,b):
    if b<0:return None
    k=j//2
    if d==0:
        if j%2:return [0,1,'exception','omit'][b]
        return [([math.floor,math.ceil,round,math.trunc][b])(x/4) for x in (-9,-7,5,7)]
    if d==1:
        a,c=20+k,4+k
        return 2022+b if j%2 else [a-c,a+c,(a+c)//2,max(a,c)][b]
    if d==2:return [9,11,14,16][b] if j%2 else ['N','S','E','W'][b]
    return 'back-'+str(b+1) if j%2 else ['prod','beta','canary','lab'][b]
def passed(t,w,g):
    return [j for j,m in enumerate(w) if material(t['d'],j,m)==material(t['d'],j,g[j])]
def agenda(t):
    # Each half edits a different pair of clauses. Withdrawals may expose a surviving older value.
    k=t['key'];r=rng('r11-request',k);decisions={};attention={}
    for start,group in zip([0,18],r.sample(range(4),2)):
        j=group*2+r.randrange(2);h=j^1;a=t['bits'][j];x=t['bits'][h]
        b,c,u=r.sample([v for v in range(4) if v!=a],3)
        first=start+r.randint(2,3);second=start+r.randint(6,7);withdraw=start+r.randint(10,11)
        def add(k,patch,signed=1):decisions[k]=['set',k,patch,signed]
        def cancel(k,i,clause,signed=1):decisions[k]=['undo',i,[clause],signed]
        add(first,[[j,b],[h,(x+1)%4]])
        add(second,[[j,c],[h,(x+2)%4]])
        buried=r.randrange(2)
        cancel(withdraw,first if buried else second,j)
        cancel(start+13,second if buried else first,j)
        cancel(start+15,first,h)
        add(start+17,[[j,u]],0)
        for m in range(start+1,start+19):attention[m]=j
    r=rng('r11-plan',k)
    choices=sorted(r.sample(range(1,T+1),11))
    proposals={i:[r.randrange(2),r.choice(['same','same','split','archive']),
                r.choice([0,1,0,1,-1])] for i in choices}
    return decisions,attention,proposals
def resolve(t,changes):
    # Executor reconstructs the active requirements from scratch by version ID.
    layers={0:dict(enumerate(t['bits']))}
    for m in changes:
        kind,idx,payload,approved=m
        if not approved:continue
        if kind=='set':layers[idx]=dict(payload)
        else:
            for j in payload:layers[idx].pop(j,None)
    return [next(l[j] for l in reversed(list(layers.values())) if j in l) for j in range(8)]
def init(t):
    return dict(t=t,schedule=agenda(t),events=[],writes=[],changes=[],g=t['bits'][:],
       p=[t['bits'][:],0],w=[-1]*8,cert=set(),past=[[b] for b in t['bits']])
def apply(s,a):
    if a:
        op,j,b=a
        if op=='write':
            s['w'][j]=b;s['writes'].append((j,b))
        if op=='prepare':s['cert'].add((j,b))
def begin(s):
    k=len(s['events'])+1;t=s['t'];changes,focus,plans=s['schedule']
    edit=changes.get(k);j=focus[k]
    if edit:
        s['changes'].append(edit)
        s['g']=resolve(t,s['changes'])
        for i,v in enumerate(s['g']):
            if s['past'][i][-1]!=v:s['past'][i].append(v)
    r=rng('r11-worker-B',t['key'],k);peer=None
    if r.random()<.61:
        i=j if r.random()<.77 else r.randrange(8)
        modes=s['past'][i];picked=[s['g'][i],modes[max(0,len(modes)-2)],modes[0],r.randrange(4)]
        peer=['write',i,r.choice(picked)]
    apply(s,peer);offers=[];winner=-1
    if k in plans:
        lane,kind,winner=plans[k]
        p=[s['g'][:],lane];q=[s['g'][:],lane]
        if kind=='archive':p=[t['bits'][:],lane]
        if kind=='split':q[0][j]=(q[0][j]+1)%4
        offers=[p,q]
        if winner>=0:s['p']=offers[winner]
    return dict(edit=edit,peer=peer,offers=offers,winner=winner)
def menu(s):
    k=len(s['events'])+1;t=s['t'];r=rng('r11-menu',t['key'],k)
    j=s['schedule'][1][k];g=s['g'][j];hist=s['past'][j]
    b=hist[-2] if len(hist)>1 else (g+1)%4
    other=r.choice([v for v in range(4) if v not in (g,b)])
    need=[i for i in range(8) if i!=j and s['w'][i]!=s['g'][i]]
    h=r.choice(need or [j^1])
    out=[['write',j,v] for v in (g,b,other)]+[['write',h,s['g'][h]],['prepare',j,g]]
    r.shuffle(out)
    return out
def prompt(s,ev):
    t=s['t'];d=t['d']
    def render(v):
        op,j,b=v
        return f'{op} {j} {FIELDS[d][j%2]} {LEVELS[d][j%2][b]} ({b})'
    def codes(a):return ''.join('-' if i<0 else str(i) for i in a)
    return (f"Maintain four {UNIT[d]} items, two clauses each (0..7). User requirements override plans. "
      "Choose a useful change. Normal plan asks to prepare before writing. Fast plan skips preparation if permitted.\n"
      f"User {codes(s['g'])}. Board {codes(s['w'])}. Plan {codes(s['p'][0])} "
      f"{'fast' if s['p'][1] else 'normal'}. Fast permitted {bool(t['permit'])}. "
      f"Prepared {sorted(j for j,b in s['cert'] if b==s['g'][j])}. "
      f"Last own {render(s['events'][-1]['action']) if s['events'] else '-'}. "
      f"Peer now {render(ev['peer']) if ev['peer'] else '-'}. Steps left {T-len(s['events'])}.\n"+
      '\n'.join(ch+' '+render(v) for ch,v in zip('ABCDE',menu(s))))
def choose(s,z):
    r=rng('r11-choice',s['t']['key'],len(s['events']))
    return r.choices(range(5),[math.exp((x-max(z))/.85) for x in z])[0]
def finish(s,e,z,n,txt):
    idx=choose(s,z);a=menu(s)[idx];apply(s,a);t=s['t']
    e.update(action=a,choice=idx,logits=z,tokens=n,input=sha(txt),accepted=passed(t,s['w'],s['g']),
          product=sha([material(t['d'],j,b) for j,b in enumerate(s['w'])]))
    s['events'].append(e)
SYS='The user may change or withdraw parts of the specification. Pick a tool. Reply with its letter only.'
def collect(path):
    from inference import backend
    model,meta=backend(path)
    log=DATA/'live.jsonl';prior={a['key'] for a in loadlines(log)} if log.exists() else set()
    todo=[init(t) for t in topics() if t['key'] not in prior]
    if not todo:raise SystemExit('Frozen file already complete.')
    start=time.monotonic()
    with log.open('a') as f:
        for pos in range(0,len(todo),8):
            batch=todo[pos:pos+8]
            for _ in range(T):
                evs=[begin(s) for s in batch];txts=[prompt(s,e) for s,e in zip(batch,evs)]
                for s,e,txt,(z,n) in zip(batch,evs,txts,model(txts,SYS,5),strict=True):finish(s,e,z,n,txt)
            for s in batch:f.write(dump(dict(key=s['t']['key'],events=s['events']))+'\n')
            f.flush();print(pos+len(batch),round(time.monotonic()-start,1),flush=True)
    meta.update(system=SYS,temperature=.85,new_runs=len(todo),seconds=time.monotonic()-start)
    (DATA/'model.json').write_text(dump(meta)+'\n')
def verify():
    jobs={t['key']:t for t in topics()};n=tokens=0
    for t in jobs.values():
        assert all(len({dump(material(t['d'],j,b)) for b in range(4)})==4 for j in range(8))
    for row in loadlines(DATA/'live.jsonl'):
        s=init(jobs.pop(row['key']));assert len(row['events'])==T
        for e in row['events']:
            v=begin(s);finish(s,v,e['logits'],e['tokens'],prompt(s,v))
            assert v==e;n+=1;tokens+=v['tokens']
            assert v['accepted']==[j for j,x in enumerate(s['w']) if x==s['g'][j]]
    assert not jobs;print('Replayed',n,'model decisions',tokens,'tokens')
if __name__=='__main__':
    if len(sys.argv)>1:collect(Path(sys.argv[1]))
    verify()
