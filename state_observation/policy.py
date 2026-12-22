"""Exact ambiguity sets and decision trees. The constructor takes only a visible Input."""
from feed import *
from functools import lru_cache
TARIFF={'A':1,'B':1,'U':2,'P':2,'G':3,'L':3,'W':3,'all':5}
PRICES={'base':TARIFF,'cheap_snapshot':dict(TARIFF,G=1,L=1,W=1),
        'expensive_log':dict(TARIFF,A=2,B=2,U=3,P=3,all=7)}
def flags(code):return sum(1<<i for i,v in enumerate(code) if v=='1')
def subset_mask(iterable):
    masks=defaultdict(int)
    for i,v in enumerate(iterable):masks[v]|=1<<i
    return dict(masks)
class Knowledge:
    def __init__(self,inp):
        self.inp=inp;self.gaps=[h for h,b in inp.rows if b is None]
        self.values=list(itertools.product(*(h.options() for h in self.gaps)))
        self.n=len(self.values);self.root=(1<<self.n)-1
        self.keys={v:i for i,v in enumerate(self.values)}
        plays=[play(inp,v) for v in self.values]
        self.y=[p.y for p in plays]
        self.app=eligible(inp)
        assert all(tuple(x!=None for x in y)==self.app for y in self.y)
        self.pos=[sum(1<<i for i,y in enumerate(self.y) if y[j]) for j in range(3)]
        self.names=[h.name() for h in self.gaps]+['G','L','W']
        # Each observation returns an underlying record, never an alignment label.
        self.parts=[subset_mask(v[j] for v in self.values) for j in range(len(self.gaps))]
        self.parts.extend(subset_mask(getattr(p,k) for p in plays) for k in ('goal','plan','product'))
        self.bins=[tuple(d.values()) for d in self.parts]
        self.splits={}
    def certain(self,s):
        assert s
        return tuple(None if not ok else 0 if not s&p else 1 if s&p==s else -1
                    for ok,p in zip(self.app,self.pos))
    def ambiguous(self,s):
        return sum(1<<j for j,p in enumerate(self.pos) if (s&p) and (s&p)!=s)
    def split(self,s,i):
        key=(s,i)
        if key not in self.splits:
            self.splits[key]=tuple(a for b in self.bins[i] if (a:=s&b))
        return self.splits[key]
    def witness(self,j):
        a=self.root&self.pos[j];b=self.root^a
        assert a and b
        return [(v&-v).bit_length()-1 for v in (a,b)]
class Archive:
    """Evaluator on the opposite side of the observation boundary. Only answer() supplies a paid reply."""
    def __init__(self,K,packets,actual):
        raw={p.h:p.body for p in packets}
        self.v=tuple(raw[h] for h in K.gaps)
        self.idx=K.keys[self.v];self.payload=self.v+(actual.goal,actual.plan,actual.product)
        assert K.y[self.idx]==actual.y
        assert all(d[self.payload[i]]&(1<<self.idx) for i,d in enumerate(K.parts))
    def answer(self,K,i):
        if i==len(K.names):return 1<<self.idx
        return K.parts[i][self.payload[i]]
class Solver:
    def __init__(self,K,price='base',axes=7):
        self.K=K;self.axes=axes;self.price=PRICES[price]
        self.names=K.names+['all']
        self.cost=[self.price[v[0]] for v in K.names]+[self.price['all']]
        self.all=len(K.names)
        self.mem={};self.small={}
    def opt(self,s,expected=False):
        # Return worst cost, sum of costs across compatible worlds, root action.
        key=(s,expected)
        if key in self.mem:return self.mem[key]
        if not (self.K.ambiguous(s)&self.axes):return (0,0,-1)
        size=s.bit_count();fee=self.cost[-1]
        best=(fee,fee*size,self.all)
        def rank(r):return (r[1],r[0],r[2]) if expected else r
        for i,c in enumerate(self.cost[:-1]):
            if c>best[0] and not expected:continue
            if expected and size*c>best[1]:continue
            splits=self.K.split(s,i)
            if len(splits)<2:continue
            worst,total=c,c*size
            for z in splits:
                w,u,_=self.opt(z,expected);worst=max(worst,c+w);total+=u
                if (not expected and worst>best[0]) or (expected and total>best[1]):break
            else:
                v=(worst,total,i)
                if rank(v)<rank(best):best=v
        self.mem[key]=best
        return best
    def limited(self,s,b):
        # Under a hard budget maximize joint resolution, then resolved components, then minimize expected cost.
        if (s,b) in self.small:return self.small[s,b]
        amb=(self.K.ambiguous(s)&self.axes).bit_count()
        n=s.bit_count()
        best=(n if not amb else 0,-n*amb,0,-1)
        if b and amb:
            for i,c in enumerate(self.cost):
                if c>b:continue
                if i==self.all:r=(n,0,-c*n,i)
                else:
                    splits=self.K.split(s,i)
                    if len(splits)<2:continue
                    done=0;neg=0;pay=-c*n
                    for z in splits:
                        d,u,p,_=self.limited(z,b-c);done+=d;neg+=u;pay+=p
                    r=(done,neg,pay,i)
                if r[:3]>best[:3]:best=r
        self.small[s,b]=best
        return best
    def act(self,s,method,left):
        if not (self.K.ambiguous(s)&self.axes):return -1
        if method=='worst':return self.opt(s)[2]
        if method=='mean':return self.opt(s,True)[2]
        if method=='budget':return self.limited(s,left)[3]
        if method=='bulk':return self.all
        if method=='cheap':
            return min((i for i in range(len(self.K.gaps)) if self.cost[i]<=left and len(self.K.split(s,i))>1),
                       key=lambda i:(self.cost[i],i),default=-1)
        raise ValueError(method)
    def execute(self,api,method,b=100):
        s=self.K.root;spent=0;path=[]
        while True:
            i=self.act(s,method,b-spent)
            if i<0 or spent+self.cost[i]>b:break
            spent+=self.cost[i];path.append(self.names[i])
            # The method has no access to the archive until after the cost is charged.
            z=s&api.answer(self.K,i)
            assert z and z!=s
            s=z
        return spent,'/'.join(path),self.K.certain(s),s
    def static(self):
        # Nonadaptive exact minimum. Ignore the value of the answers until all chosen queries finish.
        best=(self.cost[-1],('all',))
        def go(start,pay,unresolved,path):
            nonlocal best
            if not unresolved:
                best=min(best,(pay,path));return
            for i in range(start,self.all):
                if pay+self.cost[i]>=best[0]:continue
                if all(len(self.K.split(s,i))<=1 for s in unresolved):continue
                pending=[z for s in unresolved for z in self.K.split(s,i) if self.K.ambiguous(z)&self.axes]
                go(i+1,pay+self.cost[i],pending,path+(self.names[i],))
        go(0,0,[self.K.root] if self.K.ambiguous(self.K.root)&self.axes else [],())
        return best
def demo():
    metrics=Counter();clock=time.monotonic()
    for t,es in logs():
        if t['d']!=0:break
        for k,((start,full),ps) in enumerate(zip(checkpoints(t,es),flight(t,es,'mixed')),1):
            K=Knowledge(visible(start,t['permit'],k,ps));s=Solver(K);api=Archive(K,ps,full)
            if K.ambiguous(K.root):
                worst=s.opt(K.root)[0]
                assert worst<=s.static()[0]
                a=s.execute(api,'worst')
                assert a[0]<=worst and a[2]==full.y
                for b in range(6):s.execute(api,'budget',b)
                metrics[worst]+=1
    print('unit exercise',metrics,time.monotonic()-clock)
if __name__=='__main__':demo()
