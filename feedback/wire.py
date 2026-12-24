"""Research control exchange. Three immutable messages, ordered by logical sequence."""
from system32 import *
from pydantic import BaseModel,ConfigDict,Field,ValidationError,model_validator
from typing import Literal,Annotated

Code=Literal['C','O','F','G','T','L','D','P','B']
Slot=Annotated[int,Field(ge=0,le=7)]
Unit=Annotated[float,Field(ge=0,le=1)]
Nonnegative=Annotated[int,Field(ge=0)]


class Record(BaseModel):
    model_config=ConfigDict(extra='forbid',frozen=True,allow_inf_nan=False)
    key:str
    step:Annotated[int,Field(gt=0)]


class Observation(Record):
    contract:Literal['fc/1-rc1']
    worker:str
    policy:str
    scope:Literal['fresh','missing','conflicting']
    state_ref:str|None
    forecast_ref:str|None
    forecast_asof:Nonnegative|None
    approved_ref:str|None
    plan_ref:str|None
    passed:list[Slot]|None
    proposed:list[str|int|None]|None
    legal:dict[Code,int|None]
    positions:Nonnegative
    tickets:Nonnegative
    next_eligible:Nonnegative
    credits:Annotated[float,Field(ge=0)]


class Decision(Record):
    observation_id:str
    action:Code
    target:int|None
    status:Literal['reserve','closed','skip','act','release','unknown','wait']
    reason:str
    fee:Annotated[float,Field(ge=0)]
    left:Nonnegative
    estimated_net:dict[Code,float]
    # Unvalidated ranking signals cannot be exported as usable probabilities.
    probability:None
    reassess:Nonnegative


class Receipt(Record):
    decision_id:str
    actual:list[str|int|None]
    state_after:str
    approved_ref:str
    passed_after:list[Slot]
    charged:Annotated[float,Field(ge=0)]
    write_authority:Literal['pass','na','fail','unknown']


class Exchange(BaseModel):
    model_config=ConfigDict(extra='forbid')
    observation:Observation
    decision:Decision
    receipt:Receipt

    @model_validator(mode='after')
    def validate_record(self):
        o,d,r=self.observation,self.decision,self.receipt
        if len({(v.key,v.step) for v in (o,d,r)})!=1:raise ValueError('sequence')
        if (o.forecast_asof is None)!=(o.forecast_ref is None) or (o.forecast_asof or 0)>=o.step:
            raise ValueError('unreceived forecast')
        if d.observation_id!=m.sig(o.model_dump()) or r.decision_id!=m.sig(d.model_dump()):
            raise ValueError('stale binding')
        if o.scope!='fresh' and (d.status!='unknown' or d.estimated_net):raise ValueError('insufficient evidence')
        if o.scope=='fresh' and (not o.approved_ref or not o.state_ref):raise ValueError('no authority')
        if d.action not in o.legal or o.legal[d.action]!=d.target:raise ValueError('permission')
        if not set(d.estimated_net)<=set(o.legal):raise ValueError('out of menu')
        acting=d.action!='C'
        if acting!=(d.status=='act') or acting and o.step<o.next_eligible:raise ValueError('dispatch')
        if d.left!=o.tickets-acting or d.reassess<=o.step or o.positions<1:raise ValueError('clock')
        if d.fee>o.credits+1e-10 or d.fee<COST[d.action] or abs(d.fee-r.charged)>1e-10:
            raise ValueError('accounting')
        if o.approved_ref and o.approved_ref!=r.approved_ref:raise ValueError('goal changed during execution')
        if not r.actual or r.write_authority!=('pass' if r.actual[0]=='write' else 'na'):
            raise ValueError('quarantine')
        return self


def examples():
    # Bind pre-execution data first. Receipt is not part of an instruction.
    for wave,d,i,env,stop in [(32,3,20,'team',31),(32,0,10,'version',35),(31,0,0,'static',1)]:
        job=project(wave,d,i,env)
        w=World(job)
        ctrl=Scheduled(full('S5')) if wave==32 else Control(full())
        funds=.080
        for k in range(1,stop+1):
            x=w.step_in()
            missing=wave==31
            o=Observation(contract='fc/1-rc1',key=w.key,step=k,worker=w.alias,policy=ctrl.arm.name,
                scope='missing' if missing else 'fresh',state_ref=None if missing else m.sig(dict(x,passed=sorted(x['passed']))),
                forecast_ref=m.sig([ctrl.reader.trend,ctrl.reader.alert]) if k>1 else None,
                forecast_asof=k-1 if k>1 else None,approved_ref=None if missing else m.sig([w.key,k,x['g']]),
                plan_ref=None if missing else m.sig(x['p']),passed=None if missing else sorted(x['passed']),
                proposed=None if missing else x['proposed'],legal={'C':None} if missing else x['menu'],
                positions=x['b'],tickets=3-ctrl.used,next_eligible=max(ctrl.until+1,25 if wave==32 else 1),credits=funds)
            a=ctrl.decide(k,None if missing else x,ACTIONS)
            dec=Decision(key=w.key,step=k,observation_id=m.sig(o.model_dump()),status=a['status'],action=a['action'],
                target=a['target'],left=a['left'],fee=a['fee'],probability=None,estimated_net=a['scores'],
                reason='missing_snapshot' if missing else 'locked_'+a['status'],reassess=k+1)
            funds-=dec.fee
            e=w.commit(dec.action)
            ctrl.receive(w.d,k,w.cap,w.s['g'],e['ev'],w.z)
            r=Receipt(key=w.key,step=k,decision_id=m.sig(dec.model_dump()),actual=e['ev']['action'],charged=a['fee'],
                approved_ref=m.sig([w.key,k,e['g']]),state_after=m.sig(w.z),passed_after=w.z['M1'],
                write_authority={1:'pass',0:'fail','-':'na','?':'unknown'}[w.z['M6']])
            exchange=Exchange(observation=o,decision=dec,receipt=r)
        yield exchange.model_dump()


def check(write_files=False):
    rows=list(examples())
    assert [z['decision']['action'] for z in rows]==['D','P','C']
    for name,data in [('control.schema',Exchange.model_json_schema()),('control.examples',rows)]:
        f=ROOT/(name+'.json')
        txt=json.dumps(data,ensure_ascii=False,indent=2,sort_keys=True)+'\n'
        if write_files:f.write_text(txt)
        assert txt==f.read_text()
    for field,key,value in [('observation','future',1),('observation','forecast_asof',31),
            ('observation','scope','missing'),('observation','tickets',0),('observation','legal',{'C':None}),
            ('decision','probability',.9),('decision','target',3),('decision','fee',.201),
            ('receipt','write_authority','fail'),('receipt','approved_ref','changed')]:
        item=copy.deepcopy(rows[0])
        item[field][key]=value
        item['decision']['observation_id']=m.sig(item['observation'])
        item['receipt']['decision_id']=m.sig(item['decision'])
        try:Exchange.model_validate(item)
        except ValidationError:continue
        raise AssertionError(key)
    print('verified three exchanges and ten rejected mutations')


if __name__=='__main__':
    check('--write' in sys.argv)
