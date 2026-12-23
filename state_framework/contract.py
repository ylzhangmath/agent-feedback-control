
"""Typed prefix interface for the structured pilot. Cross-field rules supplement JSON Schema."""
import json
from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, Field, model_validator
import runs as r
from runs import m

N=Annotated[int,Field(ge=0)]
IDs=list[N]
Flag=Literal[0,1]
Status=Literal['known','unknown','partial','conflict','na']
Basis=Literal['receipt','rule','proxy','human','acceptance','bound']


class Record(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True,allow_inf_nan=False)


class Limits(Record):
    lo:N
    hi:N
    certain:IDs
    possible:IDs


class Datum(Record):
    status:Status
    basis:Basis
    reason:str=Field(min_length=1)
    value:IDs|list[list[IDs]]|Literal['prep','gain','harm','none']|N|None=None
    bounds:Limits|None=None
    source:str=Field(min_length=1)

    @model_validator(mode='after')
    def mask(self):
        if (self.value is not None)!=(self.status=='known'):
            raise ValueError('only known emits a value')
        if (self.bounds is not None)!=(self.status=='partial'):
            raise ValueError('partial requires bounds')
        return self


class State(Record):
    schema_id:Literal['afc/2.0-rc1/structured']
    run:str=Field(min_length=1)
    step:int=Field(ge=1)
    as_of:N
    revision:N
    goal_revision:N|None
    plan_revision:N|None
    denominator:int=Field(ge=1)
    components:int=Field(ge=1)
    cap:int=Field(ge=1)
    channel:str
    gaps:N
    fields:dict[Literal['M1','M2','M3','M4','M5','M6','B','D02','D03','D04','D05a','D05b','D06','D15'],Datum]

    @model_validator(mode='after')
    def integrity(self):
        def ids(v,n):
            return type(v) is list and all(type(i) is int and 0<=i<n for i in v) and sorted(set(v))==v
        if self.as_of<self.step or self.step>self.cap:
            raise ValueError('time')
        expected=(set(m.FIELDS)-{'D05'})|{'D05a','D05b'}
        if expected!=self.fields.keys():
            raise ValueError('incomplete fields')
        for k,d in self.fields.items():
            v=d.value
            if d.bounds:
                a=d.bounds
                if not (k=='M1' and ids(a.certain,self.denominator) and ids(a.possible,self.denominator)
                    and set(a.certain)<=set(a.possible) and len(a.certain)<=a.lo<=a.hi<=len(a.possible)):
                    raise ValueError('invalid enclosure')
            if d.status!='known':
                continue
            if k in ('M1','D15'):
                valid=ids(v,self.denominator if k=='M1' else self.components)
            elif k=='M2':
                valid=isinstance(v,list) and len(v)==3 and all(isinstance(p,list) and len(p)==2
                    and all(ids(a,self.denominator) for a in p) and not set(p[0])&set(p[1]) for p in v)
            elif k=='M3':
                valid=v in ('prep','gain','harm','none')
            elif k=='B':
                valid=v==self.cap-self.step
            else:
                valid=type(v) is int and v<=({'D06':4,'D02':self.denominator,
                          'D05a':self.step,'D05b':self.step}.get(k,1))
            if not valid:
                raise ValueError(k)
        if self.fields['M1'].value is not None and self.fields['M2'].value is not None:
            end=set(self.fields['M1'].value)
            for a,b in reversed(self.fields['M2'].value):
                if not set(a)<=end or set(b)&end:
                    raise ValueError('inconsistent transition')
                end=end.difference(a).union(b)
        return self


def emit(z,components,cap):
    masked='answer' in z
    profile=z.get('profile','recorded')
    run=z['part']+'/'+z['rid']
    k=z['k']
    src=f'{run}/{profile}/{k}'
    if masked:
        # No access to hidden revisions, prior, future or actual full-log values.
        a=dict(z['answer'],B=cap-k)
        if a['M2']!=m.U:
            x=a['M2']
            a['M2']=[list(x[i:i+2]) for i in range(0,6,2)]
        n=8
    else:
        a={i:z[i] for i in m.FIELDS}
        a['D05a'],a['D05b']=a.pop('D05')
        n=z['n']
    fields={}
    for name in sorted((set(m.FIELDS)-{'D05'})|{'D05a','D05b'}):
        v=a.get(name,m.U)
        basis='receipt' if name=='B' else 'proxy' if name=='D06' else 'rule'
        status,reason,bounds='known','prefix',None
        if v==m.NA:
            status,reason='na','outside_scope'
        elif v==m.U:
            status='unknown'
            reason=('not_reconstructed' if name not in a else 'compatible_disagreement' if masked
                    else 'unresolved_read' if name in ('M3','D05b') else 'missing_route')
            if name=='M1' and masked:
                status,basis='partial','bound'
                bounds=Limits(lo=z['lo'],hi=z['hi'],certain=z['yes'],possible=z['maybe'])
        fields[name]=Datum(status=status,reason=reason,basis=basis,source=src,
            value=json.loads(m.pack(v)) if status=='known' else None,bounds=bounds)
    return State(schema_id='afc/2.0-rc1/structured',run=run,step=k,as_of=k,revision=0,
      goal_revision=None if masked else z['gv'],
      plan_revision=None if masked or z['part']=='A' else z['pv'],
      denominator=n,components=components,cap=cap,channel=profile,gaps=z.get('gaps',0),fields=fields)


def write(rows,vis):
    caps={(p,rid):(len(g),cap) for p,_,rid,cap,g,*_ in r.runs()}
    examples=[]
    for data in (rows,vis):
        for z in data:
            state=emit(z,*caps[z['part'],z['rid']])
            if ((z['part']=='B' and z['rid']=='software03' and z['k'] in (16,17,18))
                or (z['part']=='C' and z['rid']=='software00' and z['k']==4
                    and z.get('profile','recorded') in ('recorded','mixed'))
                or (z['part']=='A' and z['rid']=='schema-008.0' and z['k']==1)):
                examples.append(state.model_dump(exclude_none=False))
    assert len(examples)==6
    schema=State.model_json_schema()
    schema['$schema']='https://json-schema.org/draft/2020-12/schema'
    for name,x in [('interface.schema',schema),('examples',examples)]:
        (r.OUT/(name+'.json')).write_text(json.dumps(x,indent=2,ensure_ascii=False,sort_keys=True)+'\n')


if __name__=='__main__':
    write(*(r.compressed(r.DATA/(name+'.jsonl.gz')) for name in ('closed','visibility')))
