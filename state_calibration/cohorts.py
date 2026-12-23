"""Use the frozen interfaces and dynamics from R19. Redirect only topic factory and archive."""
from pathlib import Path
from unittest.mock import patch
import sys
import json

ROOT=Path(__file__).resolve().parent
REPO=ROOT.parent
DATA=ROOT/'data'
OUT=ROOT/'results'
PREV=REPO/'state_prediction'
sys.path.insert(0,str(PREV))
import live, streams, design, risk
from live import a,b,c,r,m

PARTS='ABCMOSX'


def jobs(p):
    if p=='A':
        for i in range(200,212):
            for domain in a.KINDS:
                w=a.Workspace(domain,i,0)
                yield w.key,w
        return
    for d,domain in enumerate(c.DOM):
        for i in range(10):
            key=f'{domain}-r20-{p}-{i:02}'
            if p=='B':
                gen=b.rng('r10-task',key)
                t=dict(d=d,i=i,key=key,base=gen.randrange(15,45),bits=[gen.randrange(2) for _ in range(8)],
                       permit=b.rng('r10-permit',key).randrange(2))
                yield key,b.start(t)
            else:
                gen=c.rng('round11',key)
                t=dict(d=d,key=key,bits=[gen.randrange(4) for _ in range(8)],permit=gen.randrange(2))
                yield key,c.init(t)


def heldout(p):
    with patch.object(live,'DATA',DATA),patch.object(streams,'jobs',jobs):
        runs=list(streams.replay(p))
    assert len(runs)==(36 if p=='A' else 40)
    return runs


def collect(path):
    with patch.object(live,'DATA',DATA),patch.object(live,'jobs',jobs):
        live.generate(path)
    assert json.loads((DATA/'policy.json').read_text())==json.loads((PREV/'data/policy.json').read_text())
    for p in 'ABC':
        print('Verified',p,sum(len(t[7]) for t in heldout(p)))


if __name__=='__main__':
    collect(Path(sys.argv[1]))
