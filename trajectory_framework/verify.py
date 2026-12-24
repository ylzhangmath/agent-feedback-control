"""Contract tests plus a check against a recorded live decision."""
from contract import *
from audit import read
from source22 import events
from pydantic import ValidationError
from copy import deepcopy


def reject(data):
    try:
        Forecast.model_validate(data)
    except ValidationError:
        return
    raise AssertionError('accepted invalid packet')


def test():
    assert STATES==events.STATES and KEYS==events.NAMES
    for name,text in files().items():
        assert (ROOT/name).read_text()==text
    record=Forecast.model_validate_json((ROOT/'forecast.example.json').read_text())
    signal,=[v for v in read('state_warning','signals') if
            (v['rid'],int(v['k']),v['event'],v['model'],v['pct'])==(record.run,record.step,'budget','joint','90')]
    row,=[v for v in read('state_warning','alerts') if
          (v['part'],v['event'],v['model'],v['pct'])==('A','budget','joint','90')]
    assert float(row['cut'])==record.risks[0].cut and float(signal['score'])==record.risks[0].score
    assert int(signal['left'])==record.remaining
    raw=record.model_dump()
    reject(dict(raw,in_scope=False))
    reject(dict(raw,actual_event_step=37))
    reject(dict(raw,remaining=1))
    for i,s in enumerate(STATES):
        mass=[float(i==j) for j in range(27)]
        assert list(marginals(mass,[True]*27).values())==list(events.READ[i])
        try:
            marginals(mass,[False]*27)
        except ValueError:
            continue
        raise AssertionError(s)
    bad=deepcopy(raw)
    bad['risks'][0]['score']=.01
    reject(bad)
    bad=deepcopy(raw)
    bad['probabilities']['terminal']['p']=.3
    reject(bad)
    # Artificial unit fixture only. Not a forecast from an experiment.
    for k,x in zip(KEYS,[.5,.5,0.,.2,.4,.5,.6,.6]):
        raw['probabilities'][k].update(p=x,status='reference',reason='test',evidence='test')
    Forecast.model_validate(raw)
    for k,x in [('gain',.3),('by3',.8),('by20',.3),('terminal',.7),('ever',.7)]:
        bad=deepcopy(raw)
        bad['probabilities'][k]['p']=x
        reject(bad)
    reject(dict(raw,remaining=10))
    print('contract and live warning verified')


if __name__=='__main__':
    test()
