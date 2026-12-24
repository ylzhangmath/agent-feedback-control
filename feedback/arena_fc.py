"""Control-test workspace. Public state is detached from the schedule and independent scorer."""
from models import ROOT,REPO,sys,c,bank,ident,math
import json,copy,gzip,csv
from collections import Counter,defaultdict
from functools import lru_cache
import numpy as np
sys.path.insert(0,str(REPO/'state_framework'))
import engine as m

COST=dict(C=0.,O=.004,F=.006,G=.006,T=.004,L=.02,D=.025,P=.015,B=.012)
ACTIONS='COFGTLDPB'
TOOL=.001
CHECK=.00001
STATE=.00002
PRED=.00005
VALUE=.00005
SCORES=lru_cache(None)(bank)


def write(out,name,rows):
    out.mkdir(parents=True,exist_ok=True)
    seq=list(rows)
    assert seq,name
    with (out/(name+'.csv')).open('w',newline='') as f:
        wr=csv.DictWriter(f,fieldnames=list(seq[0]),lineterminator='\n')
        wr.writeheader()
        for row in seq:
            wr.writerow({k:round(float(v),9) if isinstance(v,(float,np.floating)) else v for k,v in row.items()})


def read(out,name):
    with (out/(name+'.csv')).open() as f:
        return list(csv.DictReader(f))


def store(out,name,rows):
    with gzip.GzipFile(str(out/(name+'.jsonl.gz')),'wb',mtime=0) as f:
        for z in rows:
            f.write((c.dump(z)+'\n').encode())


def load(out,name):
    with gzip.open(out/(name+'.jsonl.gz'),'rt') as f:
        yield from map(json.loads,f)


def graph(d):
    # Public prerequisites of each acceptance test. Every clause has its own deliverable.
    if d==0:
        return [list(range(0,j+1,2)) if j%2==0 else list(range(0,j,2))+[j] for j in range(8)]
    if d==1:
        return [sorted({0,j,j-j%2}) for j in range(8)]
    if d==2:
        return [sorted({j-j%2,j}) for j in range(8)]
    return [list(range(j+1)) for j in range(8)]


def project(wave,d,i,mode=None,cap=36):
    key=f'fc{wave}-{c.DOM[d]}-{i:03d}'
    rng=c.rng('agent-work',key)
    task=dict(key=key,d=d,bits=[rng.randrange(4) for _ in range(8)],permit=rng.randrange(2))
    return dict(spec=task,cap=cap,env=mode or ('static' if i%2 else 'team'))


def jobs(wave,n,domains=range(3)):
    return [project(wave,d,i) for i in range(n) for d in domains]


def ticks(job):
    if job.get('ordinary')!='tools':
        return list(range(1,job['cap']+1))
    # The published clock is unchanged. Extra slots have independent negative IDs.
    out=[]
    for k in range(1,37):
        out.append(k)
        out.extend(-i for i in range(1+(k-1)*80//36,1+k*80//36))
    return out


def schedule(job):
    t=job['spec']
    s=c.init(t)
    edits,focus,plans=s['schedule']
    if job['env']=='static':
        s['schedule']=({},focus,plans)
    tape=[]
    for k in ticks(job):
        if k<0:
            tape.append((None,None,None,[],s['g'][:]))
            continue
        before=s['w'][:]
        e=c.begin(s)
        if job['env']!='team':
            s['w']=before
            e['peer']=None
        s['events'].append({})
        selected=e['offers'][e['winner']] if e['winner']>=0 else None
        tape.append((e['edit'],e['peer'],selected,e['offers'],s['g'][:]))
    return tape


@lru_cache(None)
def values(d,j,v):
    return c.material(d,j,-1 if v is None else v)


def assess(d,x,g,needs):
    # Independent validation runs on emitted products, not receipts or M1.
    actual=[values(d,j,v) for j,v in enumerate(x)]
    target=[values(d,j,v) for j,v in enumerate(g)]
    match=[v==t for v,t in zip(actual,target)]
    return [i for i,req in enumerate(needs) if all(match[j] for j in req)]


def uniform(task,k,source):
    return c.rng('fc-choice',task,k,source).random()


@lru_cache(None)
def cumulative(alias,k):
    q=SCORES(alias)[k][1]
    weight=[math.exp((v-max(q))/.85) for v in q]
    return [sum(weight[:i+1])/sum(weight) for i in range(5)]


def ask(alias,d,j,g,p,mode,u):
    key=ident(d,j%2,g,p,mode)
    idx=next(i for i,t in enumerate(cumulative(alias,key)) if u<t or i==4)
    return (['prepare',j,g,None] if idx==4 else ['write',j,idx,0]),key


def candidates(x):
    j=x['j']
    menu={'C':None}
    if x['card']:
        menu.update(O=j,F=j,G=j,T=j)
    if x['w'][j]!=x['g'][j] or x['danger']:
        menu['L']=j
    eligible=[i for i in x['bad'] if i!=j and x['fan'][i]>1]
    if eligible:
        menu['D']=max(eligible,key=lambda i:(x['fan'][i],-i))
    if not x['fit']:
        menu['P']=-1
    if x['undo']:
        menu['B']=x['undo'][-1]
    return menu


class World:
    def __init__(self,job,alias='qwen'):
        self.job=job
        self.t=job['spec']
        self.key=self.t['key']
        self.alias=alias
        self.d=self.t['d']
        self.cap=job['cap']
        self.tape=schedule(job)
        self.times=ticks(job)
        self.calls=0
        self.req=graph(self.d)
        self.fan=[sum(i in v for v in self.req) for i in range(8)]
        self.s=m.initial(self.t['bits'],self.req,self.cap,self.t['permit'])
        self.w=[None]*8
        self.plan=[self.t['bits'][:],0]
        self.proof=set()
        self.undo={}
        self.events=[]
        self.z=None
        self.opened=False

    def step_in(self):
        assert not self.opened
        k=len(self.events)+1
        edit,peer,chosen,offers,g=self.tape[k-1]
        if edit and edit[3]:
            self.undo.clear()
        if peer:
            self.w[peer[1]]=peer[2]
            self.undo.pop(peer[1],None)
        if chosen is not None:
            self.plan=copy.deepcopy(chosen)
        # Cyclic dispatcher looks only at outstanding plan entries.
        cursor=[(k-1+i)%8 for i in range(8)]
        pending=[i for i in cursor if self.w[i]!=self.plan[0][i]]
        j=(pending or cursor)[0]
        mode='checked' if (j,g[j]) in self.proof else 'base'
        if pending:
            draw=self.times[k-1]
            def sample(source):
                return ask(self.alias,self.d,j,g[j],self.plan[0][j],mode,uniform(self.key,draw,source))
            proposed,card=sample('base')
            opt=self.job.get('ordinary')
            if opt=='redo' and self.calls<20:
                proposed=sample('retry')[0]
            if opt=='vote' and self.calls<10:
                b,d=sample('retry')[0],sample('third')[0]
                if b==d:proposed=b
            self.calls+=1
        else:
            proposed,card=['inspect',j,None,None],''
        x=dict(k=k,cap=self.cap,b=self.cap-k+1,d=self.d,g=g[:],p=copy.deepcopy(self.plan),w=self.w[:],
               permit=self.t['permit'],req=self.req,fan=self.fan,j=j,card=card,mode=mode,proposed=proposed,
               fit=int(self.plan[0]==g and self.plan[1]<=self.t['permit']),undo=list(self.undo),
               bad=[i for i in range(8) if self.w[i]!=g[i]],
               changed=int(bool(edit and edit[3])),peer=int(bool(peer)),
               danger=int(proposed[0]=='write' and proposed[2]!=g[j]))
        x['passed']=m.accepted(dict(x=x['w'],g=g,req=self.req))
        x['menu']=candidates(x)
        self.x=x
        self.opened=True
        return x

    def commit(self,a0):
        assert self.opened
        x=self.x
        assert a0 in x['menu']
        j=x['j']
        k=x['k']
        edit,peer,chosen,offers,g=self.tape[k-1]
        act=x['proposed']
        extra=''
        if a0 in 'FGT':
            mode=x['mode'] if a0=='T' else a0
            act,extra=ask(self.alias,self.d,j,g[j],self.plan[0][j],mode,uniform(self.key,k,'retry'))
        elif a0=='O':
            act=['prepare',j,g[j],None]
        elif a0 in 'LDB':
            i=x['menu'][a0]
            value=self.undo[i] if a0=='B' else g[i]
            act=['write',i,value,0]
        elif a0=='P':
            self.plan=chosen=[g[:],0]
            act=['inspect',j,None,None]
        op,i,v,lane=act
        if op=='write':
            if v!=g[i] and self.w[i]==g[i]:
                self.undo[i]=self.w[i]
            elif v==g[i]:
                self.undo.pop(i,None)
            self.w[i]=v
        if op=='prepare':
            self.proof.add((i,v))
        ev=dict(edit=edit,peer=peer,chosen=chosen,offered=bool(offers or a0=='P'),action=act)
        z=m.step(self.s,ev)
        actual=assess(self.d,self.w,g,self.req)
        assert actual==z['M1'] and self.s['g']==g and self.s['x']==self.w and self.s['plan']==self.plan
        assert z['M6']!=0 and lane in (0,None)
        row=dict(k=k,a=a0,j=j,menu=''.join(x['menu']),proposed=x['proposed'],card=x['card'],
                 extra=extra,ev=ev,x=self.w[:],g=g[:],ok=actual,plan=self.plan,
                 state=[z['M2'],z['M3'],z['M4'],z['M5'],z['M6'],z['D02'],z['D05'][0],z['D06'],z['D15']])
        self.events.append(row)
        self.z=z
        self.opened=False
        return row


def outcome(events):
    return int(len(events[-1]['ok'])==8),len(events[-1]['ok'])/8


def ci(delta,round_id):
    a=np.asarray(delta,float)
    n=len(a)
    if not n:
        return None,None
    boot=np.random.default_rng(31000+round_id).integers(n,size=(5000,n))
    return np.quantile(a[boot].mean(1),[.025,.975])


def paired(rows,key,wave):
    terms=defaultdict(list)
    for v in rows:
        terms[v['task']].append(v[key])
    means=np.array([np.mean(v) for v in terms.values()])
    lo,hi=ci(means,wave)
    return dict(n=len(terms),delta=means.mean(),lo=lo,hi=hi,positive=int(sum(means>1e-9)),
            negative=int(sum(means< -1e-9)),support=int(len(means)>=20 and means.mean()>=.01 and lo>0 and sum(means>1e-9)>=5))
