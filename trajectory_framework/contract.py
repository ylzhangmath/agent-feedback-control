"""RC1 reference contract. Exported event values are separate from internal joint mass."""
from typing import Annotated,Literal
from pydantic import BaseModel,ConfigDict,Field,model_validator
import json
from pathlib import Path
from itertools import product

ROOT=Path(__file__).resolve().parent
P=Annotated[float,Field(ge=0,le=1)]
N=Annotated[int,Field(ge=0)]
ID=Annotated[str,Field(min_length=1)]
KEYS=('gain','hold','loss','by3','by10','by20','ever','terminal')
STATES=[(v,u,t) for v,u,t in product(range(3),range(5),range(2)) if u or not t]


class Record(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True,allow_inf_nan=False)


class Probability(Record):
    status:Literal['reference','unknown','na']
    p:P|None
    reason:ID
    evidence:ID

    @model_validator(mode='after')
    def check(self):
        if (self.status=='reference')!=(self.p is not None):
            raise ValueError('Unknown and inapplicable values must be null')
        return self


class Risk(Record):
    event:ID
    endpoint:Literal['onset','confirmation','transition','deadline']
    horizon:Literal[6]
    status:Literal['alert','quiet','cooldown','detected','unknown','na']
    score:P|None
    cut:P|None
    reason:ID

    @model_validator(mode='after')
    def check(self):
        if self.status in ('quiet','alert'):
            if self.score is None or self.cut is None or (self.score>=self.cut)!=(self.status=='alert'):
                raise ValueError('wrong side of threshold or missing evidence')
        elif self.score is not None or self.cut is not None:
            raise ValueError('no numeric alert in other states')
        return self


class Forecast(Record):
    version:Literal['1.0-rc1']
    run:ID
    step:Annotated[int,Field(ge=1)]
    as_of:ID
    state_ref:ID
    goal_version:ID
    plan_version:ID|None
    policy:ID
    model:ID
    domain:ID
    channel:ID
    scope:ID
    basis:Literal['acceptance','score_proxy','slot_proxy','unknown']
    remaining:Annotated[int,Field(ge=1)]
    budget_kind:Literal['actions','logged_cap']
    trend_horizon:Literal[10]
    in_scope:bool
    probabilities:dict[str,Probability]
    risks:list[Risk]
    window:Literal['unknown','time_only','visible_option','insufficient_time']
    cost_ref:ID
    expires:Literal['next_event_or_revision']

    @model_validator(mode='after')
    def check(self):
        if set(self.probabilities)!=set(KEYS):
            raise ValueError('all endpoints need statuses')
        if len({v.event for v in self.risks})!=len(self.risks):
            raise ValueError('duplicate event')
        if not self.in_scope or self.basis=='unknown':
            if any(v.p is not None for v in self.probabilities.values()) or any(
                    v.status in ('alert','quiet') for v in self.risks):
                raise ValueError('unsupported setting')
        if self.remaining<2 and self.window!='insufficient_time':
            raise ValueError('insufficient time for two-step convention')
        p=[self.probabilities[k].p for k in KEYS]
        s=sum(x for x in p[:3] if x is not None)
        if s>1+1e-8 or (None not in p[:3] and abs(s-1)>1e-8):
            raise ValueError('incompatible trend marginals')
        f=[(min(h,self.remaining),v) for h,v in zip((3,10,20,self.remaining),p[3:7]) if v is not None]
        for (ha,a),(hb,b) in zip(f,f[1:]):
            if a>b+1e-8 or (ha==hb and abs(a-b)>1e-8):
                raise ValueError('invalid horizon ordering or clipping')
        if p[7] is not None and any(p[7]>x+1e-8 for h,x in f if h==self.remaining):
            raise ValueError('terminal requires a hit')
        if self.domain=='A' and None not in p[6:] and abs(p[6]-p[7])>1e-8:
            raise ValueError('A stops at acceptance')
        if self.remaining<=10 and self.basis!='slot_proxy' and p[7] is not None and p[0] is not None and p[7]>p[0]+1e-8:
            raise ValueError('terminal implies gain in a matched short window')
        return self


def marginals(mass,allowed):
    """Trusted producer verifies 27 cells and the upstream prefix-only mask before redaction."""
    if len(mass)!=27 or len(allowed)!=27 or abs(sum(mass)-1)>1e-8:
        raise ValueError('invalid joint mass')
    out=[0.]*8
    for (v,u,t),q,ok in zip(STATES,mass,allowed):
        if not 0<=q<=1 or (not ok and q!=0):
            raise ValueError('unsupported cell')
        for j,flag in enumerate([v==0,v==1,v==2,u==1,0<u<=2,0<u<=3,u>0,t]):
            if flag:
                out[j]+=q
    return dict(zip(KEYS,[min(x,1.) for x in out]))


def example():
    unknown=Probability(status='unknown',p=None,reason='no_matching_probability_audit',
                        evidence='R21/first_and_all_do_not_certify_R22')
    return Forecast(version='1.0-rc1',run='schema-400',step=36,as_of='after-action:36',
               state_ref='R22/A/schema-400/36',goal_version='static/schema-400',plan_version=None,
               policy='Qwen3-0.6B-4bit/menu-0.85',model='R22/joint/p90',domain='A',
               channel='full',scope='static_dependencies/menu/active',basis='acceptance',
               remaining=24,budget_kind='actions',trend_horizon=10,in_scope=True,
               probabilities={key:unknown for key in KEYS},
               risks=[Risk(event='budget',endpoint='transition',horizon=6,status='alert',
                       score=.43025073,cut=.33812877,reason='predicted_minimum_writes_exceed_balance')],
               window='time_only',cost_ref='state_warning/timing.csv#A',expires='next_event_or_revision')


def files():
    return {name:json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+'\n'
            for name,data in [('forecast.schema.json',Forecast.model_json_schema()),
                              ('forecast.example.json',example().model_dump())]}


if __name__=='__main__':
    for name,text in files().items():
        (ROOT/name).write_text(text)
