"""Sequential controller. Policy sees the published view, never the event tape or assessor."""
from choose import *
from pathlib import Path
from audit import validate,same
from dataclasses import dataclass,asdict
from statistics import mean

LOCK=json.loads((OUT/'frozen.json').read_text())


@dataclass(frozen=True)
class Arm:
    name:str
    method:str
    cap:int=3
    period:int=1
    cool:int=0
    dedup:bool=False
    price:float=1.


def full(name='full',**kw):
    return Arm(name,'full',**dict({'cool':2},**kw))


def plans30():
    return [Arm('off','off',0),Arm('period','period'),Arm('single','rule',1),
            *[Arm(s,s) for s in ['rule','threshold','state','trend']],full(),
            full('once',cap=1),full('five',cap=5),full('sparse',period=3),full('hot',cool=0),
            full('avoid',dedup=True),full('expensive',price=2)]


def heuristic(method,x,reader):
    k=x['k']
    if method=='period':
        return 'L' if k%9==0 and 'L' in x['menu'] else 'C'
    if method=='retry':
        return 'T' if k%9==0 and 'T' in x['menu'] else 'C'
    issue=x['danger']
    if method=='threshold' and x['b']>12:return 'C'
    if method in ('state','trend'):
        if 'B' in x['menu']:return 'B'
        if method=='trend' and (reader.alert[-1] or (reader.trend[0] and reader.trend[-1]<=.2)):
            issue=issue or bool(x['bad'])
        if issue and 'P' in x['menu']:return 'P'
    return 'L' if issue and 'L' in x['menu'] else 'C'


class Control:
    def __init__(self,arm):
        self.arm=arm
        self.value=arm.method in GROUPS
        self.pred=arm.method=='trend' or self.value and bool(set('trf')&set(GROUPS[arm.method]))
        self.state=arm.method in ('state','trend') or self.value
        self.reader=Reader(LOCK['prior'])
        self.used=0
        self.last=None
        self.until=0
        self.z=None

    def active(self):
        return self.arm.cap>self.used

    def receive(self,w):
        # Read only the current estimator and last receipt. The tape stays in World.
        if self.active() and self.state:
            self.z=w.z
            if self.pred:self.reader.receive(w)

    def decide(self,k,x,permit):
        arm=self.arm
        status='closed'
        action='C'
        query=estimate=forecast=valuation=alarm=0
        scores={}
        risk=None
        target=None
        sample=(k-1)%arm.period==0
        if self.active():
            estimate=int(self.state)
            forecast=int(self.pred)
            status='skip'
            if sample:
                query=1
                if x is None or not permit:
                    status='unknown'
                else:
                    assert k==x['k']
                    if self.value:
                        valuation=1
                        row=dict(f=public(x,self.z,self.reader),menu=[a for a in x['menu'] if a in permit])
                        action,status,risk,scores=choose(row,arm.method,LOCK['models'],arm.price)
                    elif arm.method=='adapter':
                        action='C'
                        if x['b']<=12 and x['danger']:
                            action='L' if 'L' in permit else 'F'
                        status='act' if action!='C' else 'release'
                    else:
                        action=heuristic(arm.method,x,self.reader)
                        status='act' if action!='C' else 'release'
                    alarm=int(status in ('act','unknown'))
                    target=x['menu'][action]
                    if action not in permit:
                        status='unknown'
                    elif action!='C' and (k<=self.until or arm.dedup and self.last==(action,target)):
                        status='wait'
                    if status!='act':
                        action='C'
                        target=None
        fee=arm.price*(CHECK*query+STATE*estimate+PRED*forecast+VALUE*valuation+COST[action])
        if action!='C':
            self.last=action,target
            self.until=k+arm.cool
            self.used+=1
        return dict(action=action,status=status,target=target,left=arm.cap-self.used,query=query,
                    estimate=estimate,forecast=forecast,value=valuation,alarm=alarm,fee=fee,risk=risk,scores=scores,
                    trend=self.reader.trend if forecast else [],warning=self.reader.alert if forecast else [])


def run(job,arm,alias='qwen',permission=ACTIONS,missing=(),controller_type=Control):
    w=World(job,alias)
    controller=controller_type(arm)
    for k in range(1,w.cap+1):
        x=w.step_in()
        rec=controller.decide(k,None if k in missing else x,permission)
        # When a ticket is consumed, still charge for its final outcome observation.
        e=w.commit(rec['action'])
        e['control']=rec
        if rec['estimate']:
            if controller.active():
                controller.receive(w)
            else:
                controller.z=w.z
                if rec['forecast']:controller.reader.receive(w)
    return w.events


def count(events,job,arm):
    obs=[e['control'] for e in events]
    edits=[(e['k'],e['a'],e['control']['target'],e['g']) for e in events if e['a']!='C']
    repeats=switch=osc=roundtrip=loss=alarms=recover=delays=repeat_alarm=0
    delay=[]
    for i,(k,a,target,g) in enumerate(edits):
        if i:
            repeats+=int(a in 'LDB' and edits[i-1][1] in 'LDB' and target==edits[i-1][2])
            switch+=int(a!=edits[i-1][1])
        if i>=2:
            osc+=int(edits[i-2][3]==edits[i-1][3]==g and edits[i-2][1]==a!=edits[i-1][1])
        t=next((j for j in range(k-1,len(events)) if set(events[j]['ok'])-
                (set(events[j-1]['ok']) if j else set())),None)
        if t is not None:delay.append(t-k+1)
    for i,e in enumerate(events):
        if i:
            loss+=len(set(events[i-1]['ok'])-set(e['ok']))
            repeat_alarm+=obs[i-1]['alarm']*obs[i]['alarm']
        if i>=2 and events[i-2]['g']==events[i-1]['g']==e['g']:
            roundtrip+=int(events[i-2]['x']==e['x']!=events[i-1]['x'])
    fields={k:sum(z[k] for z in obs) for k in ('query','estimate','forecast','value','alarm','fee')}
    y,q=outcome(events)
    return dict(name=arm.name,task=job['spec']['key'],domain=c.DOM[job['spec']['d']],env=job['env'],
            cap=job['cap'],y=y,quality=q,net=y-TOOL*len(events)-fields['fee'],
            expense=TOOL*len(events)+fields['fee'],**fields,steps=len(events),actions=len(edits),
            extra=sum(bool(e['extra']) for e in events),early=sum(k<=12 for k,*_ in edits),
            late=sum(k>24 for k,*_ in edits),unknown=sum(z['status']=='unknown' for z in obs),
            wait=sum(z['status']=='wait' for z in obs),repeat_alarm=repeat_alarm,repeat_fix=repeats,
            switch=switch,osc=osc,aba=roundtrip,loss=loss,recover=len(delay),delay=sum(delay),
            warnings=sum(bool(z['warning'] and z['warning'][-1]) for z in obs))


def conditions30():
    for j in jobs(30,24):
        yield 'main',j,'qwen',ACTIONS,[],plans30()


def evaluate_loops(conditions,out):
    rows=[]
    def generate():
        for setting,job,alias,permit,missing,arms in conditions():
            for arm in arms:
                events=run(job,arm,alias,permit,missing)
                v=count(events,job,arm)
                v.update(setting=setting,model=alias)
                rows.append(v)
                yield dict(job=job,arm=asdict(arm),model=alias,permission=permit,missing=list(missing),
                           setting=setting,events=events)
    store(out,'traces',generate())
    write(out,'runs',rows)
    return rows


def divided(n,d):
    return n/d if d else ''


def groups(rows,keys):
    pool=defaultdict(list)
    for row in rows:pool[tuple(row[k] for k in keys)].append(row)
    for vals,sub in pool.items():
        yield dict(zip(keys,vals)),sub


def metrics(rows,keys):
    for group,sub in groups(rows,keys):
        means={key:mean(v[key] for v in sub) for key in sub[0] if key not in
               ('cap','name','task','domain','env','setting','model')}
        f=means
        yield dict(**group,n=len(sub),**means,coverage=divided(f['query']-f['unknown'],f['query']),
                    alarm_repeat=divided(f['repeat_alarm'],f['alarm']),osc_rate=divided(f['osc'],f['actions']),
                    fixed_again=divided(f['repeat_fix'],f['actions']),recovered=divided(f['recover'],f['actions']),
                    lag=divided(f['delay'],f['recover']),autonomous=1-f['actions']/f['steps'])


def compare(sub,a,b,wave):
    pairs=[]
    for key,g in groups(sub,['task','model','setting']):
        ts={z['name']:z for z in g}
        assert len(ts)==len(g)
        i,j=ts[a],ts[b]
        d=i['y']-j['y']
        saving=j['expense']-i['expense']
        pairs.append(dict(task=i['task'],y=d,save=saving,net=d+saving,double=d+saving+j['fee']-i['fee']))
    row=dict(a=a,b=b,episodes=len(pairs),wins=sum(z['y']>0 for z in pairs),hurt=sum(z['y']<0 for z in pairs))
    for key in ('net','y','save','double'):
        for field,v in paired(pairs,key,wave).items():
            if field in ('delta','lo','hi') or key=='net':row[key+'_'+field]=v
    return row


def build30(out):
    rows=evaluate_loops(conditions30,out)
    write(out,'means',metrics(rows,['name']))
    write(out,'slices',metrics(rows,['name','domain','env']))
    pairs=[('full',s) for s in ('once','rule','off','five','sparse','hot','avoid','expensive','single')]
    pairs+=[(s,'off') for s in ('rule','state','trend','period','single','threshold')]+[('rule','single')]
    write(out,'tests',[compare(rows,a,b,30) for a,b in pairs])


def verify(out,build):
    recs=read(out,'runs')
    num=steps=0
    schedules={}
    for r,row in zip(load(out,'traces'),recs,strict=True):
        a=Arm(**r['arm'])
        job=r['job']
        events=r['events']
        task=job['spec']['key']
        assert row['task']==task and row['name']==a.name and row['model']==r['model']
        y,q=validate(job,events,r['model'])
        assert y==int(row['y']) and q==float(row['quality'])
        num+=1
        steps+=len(events)
        prefix=[(z['g'],z['ev']['edit'],z['ev']['peer']) for k,z in zip(ticks(job),events) if k>0]
        assert schedules.setdefault((task,len(prefix)),prefix)==prefix
        fee=0
        left=a.cap
        for e in events:
            z=e['control']
            assert z['action']==e['a'] in r['permission'] and e['a'] in e['menu']
            if z['status']!='act':assert e['a']=='C'
            if e['k'] in r['missing'] and z['query']:assert z['status']=='unknown'
            if e['a']!='C':
                assert z['query'] and z['status']=='act'
                left-=1
            assert left>=0 and z['left']==left
            fee+=COST[e['a']]+z['query']*CHECK+z['forecast']*PRED+z['estimate']*STATE+z['value']*VALUE
            if z['trend'] and z['trend'][0]:
                t=z['trend']
                assert abs(sum(t[1:4])-1)<1.e-6 and all(-1.e-6<=v<=1.000001 for v in t)
        if job.get('ordinary'):
            assert job['cap']==(116 if job['ordinary']=='tools' else 36)
            assert not any(e['a']!='C' for e in events)
            card_count=sum(bool(e['card']) for e in events)
            extras={'redo':min(card_count,20),'vote':min(card_count,10)*2,'tools':0}[job['ordinary']]
            assert extras==int(row['extra'])
            fee+=.004*extras
        if out.name=='r32':
            assert fee+len(events)*TOOL<=.11600001
            if a.name.startswith('S'):
                assert not any(e['a']!='C' for e in events[:24])
        assert abs(fee*a.price-float(row['fee']))<1.e-8
        assert abs(y-fee*a.price-len(events)*TOOL-float(row['net']))<1.e-8
    print(out.name,'validated',num,steps,flush=True)
    same(out,build)


if __name__=='__main__':
    if 'verify' in sys.argv:verify(ROOT/'r30',build30)
    else:build30(ROOT/'r30')
