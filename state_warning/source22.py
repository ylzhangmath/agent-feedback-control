"""New executions on the unchanged five-action policy. No model decisions leave the simulator."""
import sys,json
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent
REPO=ROOT.parent
DATA=ROOT/'data'
OUT=ROOT/'results'
sys.path.insert(0,str(REPO/'state_decision'))
import source21 as prior
from source21 import a,b,c,live,streams,r,m,events,prev


def jobs(p):
    if p=='A':
        for i in range(400,408):
            for kind in a.KINDS:
                w=a.Workspace(kind,i,0)
                yield w.key,w
    else:
        for d,domain in enumerate(c.DOM):
            for i in range(10):
                key=f'{domain}-r22-{p}-{i:02}'
                if p=='C':
                    gen=c.rng('round11',key)
                    yield key,c.init(dict(key=key,d=d,bits=[gen.randrange(4) for _ in range(8)],
                                          permit=gen.randrange(2)))
                else:
                    gen=b.rng('r10-task',key)
                    yield key,b.start(dict(key=key,d=d,i=i,base=gen.randrange(15,45),
                        bits=[gen.randrange(2) for _ in range(8)],permit=b.rng('r10-permit',key).randrange(2)))


def replay(p):
    with patch.object(live,'DATA',DATA),patch.object(streams,'jobs',jobs):
        result=list(streams.replay(p))
    assert len(result)==(24 if p=='A' else 40)
    return result


if __name__=='__main__':
    with patch.object(live,'DATA',DATA),patch.object(live,'jobs',jobs):
        live.generate(Path(sys.argv[1]))
    assert json.loads((DATA/'policy.json').read_text())==json.loads((prior.DATA/'policy.json').read_text())
    for p in 'ABC':
        print('verified',p,len(replay(p)))
