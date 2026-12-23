
"""Cross-task snapshot, deliberately independent of the pilot's fixed fields and event alphabet."""
import json
from typing import Literal, Annotated
from pydantic import Field, model_validator, ValidationError
from contract import Record, Status, Basis, N
import runs as r

Name=Annotated[str,Field(min_length=1)]


class Evidence(Record):
    status:Status
    basis:Basis
    reason:Name
    refs:list[Name]
    missing:list[Name]
    scope:Name

    @model_validator(mode='after')
    def check_evidence(self):
        if self.status in ('known','conflict','partial') and not self.refs:
            raise ValueError('missing support')
        if self.status=='conflict' and len(set(self.refs))<2:
            raise ValueError('conflict requires alternative receipts')
        if self.status in ('partial','unknown') and not self.missing:
            raise ValueError('explain uncertainty')
        return self


class Acceptance(Evidence):
    units:list[Name]|None
    passed:list[Name]
    failed:list[Name]
    lower:N|None
    upper:N|None

    @model_validator(mode='after')
    def check_units(self):
        settled=self.passed+self.failed
        if len(set(settled))!=len(settled):
            raise ValueError('overlap')
        if self.status in ('conflict','unknown','na') and (settled or self.units is not None):
            raise ValueError('no aggregate claim')
        if not self.units:
            if self.status=='known' or self.lower is not None or self.upper is not None:
                raise ValueError('no denominator')
        else:
            n=len(self.units)
            if len(set(self.units))!=n or set(settled)-set(self.units):
                raise ValueError('unit ids')
            if self.lower is None or self.upper is None or not (
                     len(self.passed)<=self.lower<=self.upper<=n-len(self.failed)):
                raise ValueError('interval')
            if self.status=='known' and len(settled)!=n:
                raise ValueError('unresolved IDs')
        if self.basis=='proxy' and self.status in ('known','partial'):
            raise ValueError('keep proxy in extensions')
        return self


class Change(Record):
    actor:Name
    kind:Literal['goal','peer','agent','evidence']
    added:list[Name]
    lost:list[Name]

    @model_validator(mode='after')
    def disjoint(self):
        v=self.added+self.lost
        if len(v)!=len(set(v)):
            raise ValueError('ambiguous change')
        return self


class Changes(Evidence):
    events:list[Change]|None

    @model_validator(mode='after')
    def change_status(self):
        if (self.events is not None)!=(self.status in ('known','partial')):
            raise ValueError('absent is not empty')
        return self


class Reading(Evidence):
    value:bool|float|Name|list[Name]|None

    @model_validator(mode='after')
    def gated(self):
        if (self.value is not None)!=(self.status=='known'):
            raise ValueError('atomic readings must abstain')
        if self.status=='partial':
            raise ValueError('split into atomic readings')
        return self


class Budget(Reading):
    unit:Name
    value:float|None


class Predicate(Reading):
    value:bool|None


class Snapshot(Record):
    schema_id:Literal['afc/2.0-rc1']
    run:Name
    step:N
    as_of:N
    revision:N
    goal_ref:Name|None
    plan_ref:Name|None
    artifact_ref:Name|None
    input_ref:Name
    M1:Acceptance
    M2:Changes
    M5:Predicate
    M6:dict[Name,Predicate]=Field(min_length=1)
    B:dict[Name,Budget]=Field(min_length=1)
    extensions:dict[Annotated[str,Field(pattern='^(task|diag)/.+$')],Reading]

    @model_validator(mode='after')
    def validate_header(self):
        if self.as_of<self.step:
            raise ValueError('cut')
        if self.M1.status=='known' and (not self.goal_ref or not self.artifact_ref):
            raise ValueError('unbound acceptance')
        if self.M5.status=='known' and not self.goal_ref:
            raise ValueError('unbound goal')
        if self.M1.status=='known' and self.M2.status=='known':
            valid=set(self.M1.passed)
            for change in reversed(self.M2.events):
                if set(change.lost)&valid or not set(change.added)<=valid:
                    raise ValueError('events inconsistent with acceptance')
                valid=valid.difference(change.added).union(change.lost)
        return self


def receipt(ref,scope,status='known',basis='rule',reason='prefix',missing=None):
    return dict(refs=[ref],scope=scope,status=status,basis=basis,reason=reason,missing=missing or [])


def closed(z):
    ref=z['fields']['B']['source']
    f=z['fields']
    def support(k):
        it=f[k]
        return receipt(ref,k,it['status'],it['basis'],it['reason'],
               [it['reason']] if it['status']=='unknown' else [])
    def predicate(k):
        v=f[k]['value']
        return dict(**support(k),value=bool(v) if v is not None else None)
    ids=[str(i) for i in range(z['denominator'])]
    yes=list(map(str,f['M1']['value']))
    changes=[dict(kind=t,actor=t,added=list(map(str,a)),lost=list(map(str,b)))
              for t,(a,b) in zip(('goal','peer','agent'),f['M2']['value'],strict=True)]
    return Snapshot(schema_id='afc/2.0-rc1',run=z['run'],step=z['step'],as_of=z['as_of'],revision=0,
       goal_ref=z['run']+'/goal/'+str(z['goal_revision']),plan_ref=z['run']+'/plan/'+str(z['plan_revision']),
       artifact_ref=ref+'/product',input_ref=ref,
       M1=dict(**support('M1'),units=ids,passed=yes,failed=[i for i in ids if i not in yes],
                lower=len(yes),upper=len(yes)),M2=dict(**support('M2'),events=changes),M5=predicate('M5'),
       M6={'route_license':predicate('M6')},B={'actions':dict(**support('B'),unit='step',value=f['B']['value'])},
       extensions={'task/M4':predicate('M4'),'diag/D03':predicate('D03'),'diag/D04':predicate('D04')})


def software():
    log=next(z for z in r.compressed(r.REPO/'state_trajectory/data/software.jsonl.gz')
             if z['task']=='astropy__astropy-13236' and z['sample']==1)
    run='OpenHands/'+log['task']+'/1'
    for k in (15,16):
        ref=f'{run}/{k}'
        def absent(key):
            return receipt(ref,key,'unknown','receipt','unobserved',[key])
        def empty(key):
            return dict(**absent(key),value=None)
        w,c,rc,_=log['events'][k-1]
        assert (w,c,rc)==((1,0,None) if k==15 else (0,1,0))
        yield Snapshot(schema_id='afc/2.0-rc1',run=run,step=k,as_of=k,revision=0,
            goal_ref=None,artifact_ref=None,plan_ref=None,input_ref=ref,
            M1=dict(**absent('midpoint_acceptance'),units=None,passed=[],failed=[],lower=None,upper=None),
            M2=dict(**absent('before_after'),events=None),M5=empty('plan'),
            M6={'scope':empty('permission')},B={'actions':dict(**empty('cap'),unit='step')},
            extensions={'task/role':dict(**receipt(ref,'role',basis='proxy'),value='write' if w else 'check'),
                'task/exit':dict(**receipt(ref,'return_code',basis='receipt'),value=float(rc))
                       if rc is not None else empty('return_code')})


def generate(check=False):
    examples=json.loads((r.OUT/'examples.json').read_text())
    items=[closed(z) for z in examples if z['run'].startswith('B/')]
    items+=list(software())
    assert len(items)==5
    schema=Snapshot.model_json_schema()
    schema['$schema']='https://json-schema.org/draft/2020-12/schema'
    data=[x.model_dump() for x in items]
    for x in data:
        Snapshot.model_validate(x)
    # Negative controls. A successful tool proxy cannot create acceptance.
    for bad in [dict(basis='proxy'),dict(lower=9),dict(units=None),dict(failed=['1'])]:
        try:
            Snapshot.model_validate({**data[0],'M1':{**data[0]['M1'],**bad}})
        except ValidationError:
            continue
        raise AssertionError(bad)
    for name,v in [('state.schema',schema),('state.examples',data)]:
        path=r.ROOT/(name+'.json')
        raw=json.dumps(v,indent=2,ensure_ascii=False,sort_keys=True)+'\n'
        if check:
            assert path.read_text()==raw
        else:
            path.write_text(raw)


if __name__=='__main__':
    generate()
