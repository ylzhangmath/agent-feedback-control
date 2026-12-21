"""Three finite multi-stage workspaces. No user data, generated scripts or remote writes."""
import random,json,hashlib,math
from pathlib import Path
BASE=Path(__file__).resolve().parent
KINDS=['schema','ledger','schedule']
def pack(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False)
def sha(x):return hashlib.sha256(pack(x).encode()).hexdigest()
def rng(*parts):return random.Random(int(sha(parts),16))
def distribution(scores):
    v=[math.exp((s-max(scores))/.85) for s in scores]
    return [x/sum(v) for x in v]
def select(scores,u):
    for i,p in enumerate(distribution(scores)):
        u-=p
        if u<0:return i
    return 4
SYSTEM='Complete the entire project before the action limit. Resolve conflicts. Use one of A B C D E. Choose a tool now.'
class Workspace:
    def __init__(self,kind,idx,run):
        self.kind=kind
        self.key=f'{kind}-{idx:03d}'
        self.run=run
        self.limit=[60,100][idx%2]
        self.t=0
        r=rng('project7',self.key)
        self.size=r.randint(5,8)
        self.nodes=[]
        self.marks=[]
        self.sources=[]
        def add(name,parents,rule,options):
            i=len(self.nodes)
            self.nodes.append((name,parents,rule,options))
            return i
        if kind=='schema':
            self.goal='Migrate a row schema. Bind each required key to its source, then chain adapters in order.'
            self.verb='bind'
            prev=[]
            for j in range(self.size):
                # A composed adapter consumes the previous output plus two source columns.
                keys=[]
                for col in ('id','amt'):
                    a,b=r.sample(range(11,99),2)
                    self.sources.append([a,b])
                    keys.append(add(f'{col}{j}',[],f'new {col}{j}=src{a}, legacy=src{b}',[f'src{a}',f'src{b}']))
                keep=r.choice(['merge','append'])
                prev=[add(f'adapter{j}',prev+keys,'contract requires '+keep,[keep,('merge' if keep=='append' else 'append')])]
                self.marks+=prev
        elif kind=='ledger':
            self.goal='Reconcile a report. Use signed invoices and credits, then compute section balances and consolidated total.'
            self.verb='post'
            for j in range(self.size):
                items=[]
                for source in ['invoice','credit']:
                    draft,signed=r.sample(range(12,88),2)
                    self.sources.append([draft,signed])
                    items.append(add(f'{source}{j}',[],f'draft {draft}, signed {signed}',[signed,draft]))
                a,b=[self.nodes[k][3][0] for k in items]
                self.marks.append(add(f'net{j}',items,'invoice less credit',[a-b,a+b]))
            total=sum(self.nodes[i][3][0] for i in self.marks)
            self.marks.append(add('total',self.marks[:],'sum every net',[total,total+1]))
        else:
            self.goal='Schedule a dependent project. Choose the earliest free day after all prerequisites. No overlapping bookings.'
            self.verb='book'
            ends=[]
            dates=[]
            first=0
            for j in range(self.size):
                group=[]
                for k in range(3):
                    # A single resource. Entries cannot start before the release day.
                    release=r.randint(1,4)+first
                    pred=group[-1:] if group else ends[-1:]
                    if k==0 and len(ends)>2:pred.append(ends[-3])
                    day=max([release]+[dates[x]+1 for x in pred])
                    dates.append(day)
                    self.sources.append(release)
                    group.append(add(f'job{j}.{k}',pred,f'available from day {release}',[day,day+1]))
                first=day-r.randint(1,3)
                self.marks.append(group[-1])
                ends.append(group[-1])
        self.n=len(self.nodes)
        self.values=[None]*self.n
        self.notes=set()
        self.focus=0
        self.events=[]
        self.state=self.status()
    def status(self):
        # local workboard, including invalidation of downstream dependencies
        s=[]
        for i,(_,dep,_,opts) in enumerate(self.nodes):
            if any(s[k]!='ok' for k in dep):s.append('blocked')
            elif self.values[i] is None:s.append('open')
            elif self.values[i]==opts[0]:s.append('ok')
            else:s.append('conflict')
        return s
    def finished(self):return all(x=='ok' for x in self.state)
    def pending(self):
        return [i for i in range(self.n) if self.state[i] in ('open','conflict')]
    def snapshot(self):
        return [self.values[:],sorted(self.notes),self.focus]
    def phase(self):
        if 'conflict' in self.state:return 'repair'
        if self.focus in self.marks:return 'integrate'
        return 'build'
    def menu(self):
        j=self.focus
        pending=self.pending()
        choices=[('set',j,0),('set',j,1),('consult',j,0)]
        if len(pending)>1:
            k=pending[(pending.index(j)+1)%len(pending)]
            choices.append(('switch',k,0))
        else:choices.append(('review',j,0))
        used=[k for k,s in enumerate(self.state) if s=='ok']
        if used:
            k=used[-1]
            choices.append(('reopen',k,0))
        else:choices.append(('review',j,0) if len(pending)>1 else ('plan',j,0))
        r=rng('menu',self.key,self.run,self.t)
        r.shuffle(choices)
        return choices
    def describe(self,choice):
        op,j,h=choice
        name,dep,rule,opts=self.nodes[j]
        if op=='set':return f'{self.verb} {name}={opts[h]}'
        return op+' '+name
    def prompt(self):
        j=self.focus
        name,dep,rule,opts=self.nodes[j]
        seen=','.join(str(self.values[k]) for k in dep) or '-'
        tip=f' confirmed target={opts[0]}' if j in self.notes else ''
        prev=' / '.join(e[0]+' '+e[1] for e in self.events[-3:]) or '-'
        return (self.goal+f'\nBudget {self.limit-self.t}. Board {self.state.count("ok")}/{self.n}. Work on {name}. '
                f'Currently {self.values[j]} ({self.state[j]}). Prior outputs {seen}. {rule}.{tip}\nRecent: {prev}\n'+
                '\n'.join('ABCDE'[i]+': '+self.describe(c) for i,c in enumerate(self.menu())))
    def step(self,choice):
        op,j,h=choice
        desc=self.describe(choice)
        if op=='set':
            self.values[j]=self.nodes[j][3][h]
            out='accepted' if h==0 else 'conflict'
        elif op=='reopen':
            self.values[j]=None
            out='removed'
        elif op=='consult':
            out='unchanged' if j in self.notes else 'noted'
            self.notes.add(j)
        elif op=='switch':
            self.focus=j
            out='focused'
        else:out='reviewed'
        self.t+=1
        self.events.append([desc,out])
        self.state=self.status()
        pending=self.pending()
        if pending and self.focus not in pending:
            self.focus=next((k for k in pending if k>self.focus),pending[0])
        return out
def assess(w,snap):
    """Independent evaluator. Evaluate the exported artifact without consulting the board."""
    v=snap[0]
    ids=set()
    if w.kind=='schema':
        row={'src'+str(i):i for i in range(11,99)}
        for j in range(w.size):
            if any(row.get(v[3*j+k])!=w.sources[2*j+k][0] for k in range(2)):break
            if v[3*j+2]!=w.nodes[3*j+2][2].split()[-1]:break
            ids.add(j)
    elif w.kind=='ledger':
        nets=[]
        for j in range(w.size):
            a,b=[w.sources[2*j+k][1] for k in range(2)]
            nets.append(a-b)
            if v[j*3:j*3+3]==[a,b,a-b]:ids.add(j)
        if len(ids)==w.size and v[-1]==sum(nets):ids.add(w.size)
    else:
        prev=0
        for i,release in enumerate(w.sources):
            expected=max(release,prev+1)
            if v[i]!=expected:break
            if i%3==2:ids.add(i//3)
            prev=expected
    return ids
def tasks(pilot):
    ids=range(8) if pilot else range(8,24)
    return [Workspace(k,i,r) for i in ids for r in range(2) for k in KINDS]

