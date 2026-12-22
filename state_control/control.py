"""Exact query/command trees. Controllers receive only a visible R12 input until a paid reply."""
from pathlib import Path
import sys
BASE=Path(__file__).resolve().parent
OBS=BASE.parent/'state_observation'
sys.path.insert(0,str(OBS))
from policy import Knowledge,Archive,Solver,TARIFF,subset_mask
from feed import *
ROOT=BASE;OUT=BASE/'results';DATA=BASE/'data'
for p in (DATA,OUT):p.mkdir(exist_ok=True)
def table(name,folder=OUT):
    with (folder/(name+'.csv')).open() as f:return list(csv.DictReader(f))
def cases(profile='mixed',seed=0):
    for t,es in logs():
        for k,((start,full),ps) in enumerate(zip(checkpoints(t,es),flight(t,es,profile,seed=seed)),1):
            obs=visible(start,t['permit'],k,ps)
            yield t,k,obs,ps,full

# -1 means no local command. Empty goal means leave the plan untouched.
class Command(NamedTuple):
    value:int=-1
    goal:tuple=()
    @property
    def arm(self):return ('keep','fix','plan','both')[int(self.value>=0)+2*int(bool(self.goal))]
    def text(self):return self.arm+('/'+str(self.value) if self.value>=0 else '')+('/'+''.join(map(str,self.goal)) if self.goal else '')
def focus(inp):
    return next(h.arg for h,_ in inp.rows if h.k==inp.k and h.typ=='A')
def minimum(st,op,j,permit):
    v=st.goal[j]
    local=st.product[j]==v if op=='write' else (j,v) in st.cert
    valid=st.plan[0]==st.goal and st.plan[1]<=permit
    return Command(-1 if local else v,() if valid else st.goal)
def run_action(t,st,op,j,a):
    """Separate actuator. No access to st.goal while applying the concrete command."""
    g,lane=st.plan
    board=list(st.product);cert=set(st.cert)
    if a.goal:g,lane=a.goal,t['permit']
    if a.value>=0:
        cert.add((j,a.value))
        if op=='write':board[j]=a.value
    return st._replace(plan=(g,lane),product=tuple(board),cert=frozenset(cert))
def assess(t,st,op,j,a):
    post=run_action(t,st,op,j,a)
    valid=int(post.plan[0]==post.goal and post.plan[1]<=t['permit'])
    passed=old.passed(t,post.product,post.goal)
    local=int(j in passed if op=='write' else (j,post.goal[j]) in post.cert)
    return valid,local,len(passed)
def members(s):
    while s:
        x=s&-s
        yield x.bit_length()-1
        s-=x
class Problem:
    def __init__(self,obs):
        self.K=K=Knowledge(obs)
        self.op,self.j=focus(obs)
        self.permit=obs.permit
        self.states=[play(obs,v).state for v in K.values]
        self.best=[minimum(st,self.op,self.j,obs.permit) for st in self.states]
        self.fixfee=2 if self.op=='write' else 1
        # Generate exactly all potentially acceptable commands, by the worlds in which they work.
        accept=defaultdict(int)
        for i,(st,a) in enumerate(zip(self.states,self.best)):
            targets=[st.goal[self.j]]
            goals=[st.goal]
            if a.value<0:
                # Preparation is additive. Even an irrelevant certificate leaves an
                # existing valid one intact. Such paid commands are dominated by keep.
                if self.op=='prepare':targets=[0,1,2,3]
                targets.insert(0,-1)
            if not a.goal:goals.insert(0,())
            for v,g in itertools.product(targets,goals):accept[Command(v,g)]|=1<<i
        self.accept=accept
        self.diagnostic=Solver(K)
        self._fees={}
    def fee(self,a):
        return self.fixfee*int(a.value>=0)+3*int(bool(a.goal))
    def options(self,slack):
        if slack not in self._fees:
            eligible=[]
            groups=subset_mask(self.fee(a) for a in self.best)
            for a,m in self.accept.items():
                c=self.fee(a)
                support=m&sum(b for v,b in groups.items() if c-v<=slack)
                if support:eligible.append((c,a,support))
            self._fees[slack]=sorted(eligible)
        return self._fees[slack]
    def pair(self,slack):
        # Only claim a two-world obstruction where one actually exists.
        opts=self.options(slack)
        for i in range(self.K.n):
            union=0
            for c,a,m in opts:
                if m>>i&1:union|=m
            other=self.K.root^union
            if other:return i,next(members(other))
        return None
class Tree:
    """Worst total cost (or uniform sum), including action at the leaf. No chance model in worst mode."""
    def __init__(self,p,slack=99,mode='worst',obs_scale=1,act_scale=1):
        self.p=p;self.K=p.K;self.mode=mode;self.slack=slack
        self.expected=mode=='mean'
        self.choices=p.options(slack);self.act_scale=act_scale
        self.names=p.diagnostic.names;self.all=len(self.names)-1
        self.price=[c*obs_scale for c in p.diagnostic.cost]
        self.known=subset_mask(p.fee(a)*act_scale for a in p.best)
        self.memo={};self.term={}
    def stop(self,s):
        if s not in self.term:
            self.term[s]=next(((c*self.act_scale,a) for c,a,m in self.choices if s&m==s),None)
        return self.term[s]
    def aggregate(self,s):
        if self.expected:return sum(c*(m&s).bit_count() for c,m in self.known.items())
        return max(c for c,m in self.known.items() if m&s)
    def solve(self,s):
        # (value, first command or query id); prefer stopping on a tie.
        if s in self.memo:return self.memo[s]
        weight=s.bit_count() if self.expected else 1
        diag=self.mode in ('joint','first') and self.K.ambiguous(s)
        stop=None if diag else self.stop(s)
        best=(stop[0]*weight,stop[1]) if stop else (math.inf,None)
        lower=self.aggregate(s)
        if best[0]>lower+min(self.price)*weight:
            forced=self.mode=='first' and diag
            ids=[self.p.diagnostic.opt(s)[2]] if forced else range(self.all+1)
            for i in ids:
                q=self.price[i]*weight
                if q+lower>=best[0]:continue
                if i==self.all:val=lower
                else:
                    parts=self.K.split(s,i)
                    if len(parts)<2:continue
                    val=0
                    for z in parts:
                        v=self.solve(z)[0]
                        val=val+v if self.expected else max(val,v)
                        if q+val>=best[0]:break
                if q+val<best[0]:best=q+val,i
        assert best[1] is not None
        self.memo[s]=best
        return best
    def bounds(self,s):
        """Worst cost of the selected tree, also when the policy optimizes its uniform mean."""
        _,a=self.solve(s)
        if isinstance(a,Command):return self.p.fee(a)*self.act_scale
        if a==self.all:return self.price[a]+max(v for v,m in self.known.items() if s&m)
        return self.price[a]+max(self.bounds(z) for z in self.K.split(s,a))
    def execute(self,api,budget=None):
        s=self.K.root;path=[];paid=0
        if budget is not None and self.bounds(s)>budget:return None
        while True:
            _,i=self.solve(s)
            if isinstance(i,Command):
                assert s&self.p.accept[i]==s
                return i,paid,'|'.join(path),s
            paid+=self.price[i];path.append(self.names[i])
            reply=api.answer(self.K,i)
            assert s&reply and s&reply!=s
            s&=reply
def encode(d):
    return 'unknown' if d is None else d[1].text()
def describe(p,tree):
    K=p.K;s=K.root
    stop=tree.stop(s);v,act=tree.solve(s)
    if not p.options(99) or not any(m==s for c,a,m in p.options(99)):return 'no_common'
    if not stop:return 'slack'
    return 'stop' if isinstance(act,Command) else 'cheaper'
