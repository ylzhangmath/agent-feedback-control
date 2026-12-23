"""R21 real executor, including three genuinely new actions on each late-change branch."""
import json
import sys
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
REPO=ROOT.parent
DATA=ROOT/'data'
OUT=ROOT/'results'
sys.path.insert(0,str(REPO/'state_calibration'))
import cohorts as prev
from cohorts import a,b,c,live,streams,r,m
import events
from joint20 import fit,distribution,calibrate,tilt,conflicts
PARTS='ABCDOSX'


def jobs(p):
    if p=='A':
        for i in range(300,306):
            for kind in a.KINDS:
                w=a.Workspace(kind,i,0)
                yield w.key,w
        return
    for d,domain in enumerate(c.DOM):
        for i in range(12 if p=='C' else 10):
            key=f'{domain}-r21-{("B" if p=="D" else p)}-{i:02}'
            if p=='C':
                gen=c.rng('round11',key)
                yield key,c.init(dict(key=key,d=d,bits=[gen.randrange(4) for _ in range(8)],
                                      permit=gen.randrange(2)))
            else:
                gen=b.rng('r10-task',key)
                w=b.start(dict(key=key,d=d,i=i,base=gen.randrange(15,45),bits=[gen.randrange(2) for _ in range(8)],
                               permit=b.rng('r10-permit',key).randrange(2)))
                if p=='D':
                    req=w['agenda'][0]
                    for k,j in zip((30,32),b.rng('r21-late',key).sample(range(8),2)):
                        assert k not in req
                        req[k]=[j,1]
                yield key,w


def replay(p):
    # D stores only the three continuation records. Its input at k=29 is shared verbatim.
    def records(_):
        tails={z['key']:z['events'] for z in live.read('D')}
        for x in live.read('B'):
            yield dict(key=x['key'],events=x['events'][:29]+tails.pop(x['key']))
        assert not tails
    with patch.object(live,'DATA',DATA),patch.object(streams,'jobs',lambda _:jobs(p)):
        if p=='D':
            with patch.object(streams,'read',records):
                result=list(streams.replay('B'))
        else:
            result=list(streams.replay(p))
    assert len(result)==dict(A=18,B=40,C=48,D=40)[p]
    return result


def branch(path):
    from inference import backend
    infer,meta=backend(path)
    original={x['key']:x['events'] for x in live.read('B')}
    done={x['key'] for x in live.read('D')}
    queue=[]
    for key,w in jobs('D'):
        if key in done:
            continue
        for ev in original[key][:29]:
            card,e=live.incoming('B',w)
            check,last=live.act('B',w,card,e,ev['logits'],ev['tokens'])
            assert check==ev and not last
        queue.append((key,w,[]))
    with (DATA/'D.jsonl').open('a') as out:
        for start in range(0,len(queue),8):
            group=queue[start:start+8]
            for k in (30,31,32):
                opened=[live.incoming('B',w) for _,w,_ in group]
                responses=infer([card for card,_ in opened],live.PROMPT['B'],5)
                for (_,w,tail),(card,e),(scores,tok) in zip(group,opened,responses,strict=True):
                    ev,last=live.act('B',w,card,e,scores,tok)
                    assert last==(k==32)
                    tail.append(ev)
            for key,_,tail in group:
                out.write(m.pack(dict(key=key,events=tail))+'\n')
            out.flush()


def collect(path):
    with patch.object(live,'DATA',DATA),patch.object(live,'jobs',jobs):
        live.generate(path)
        assert json.loads((DATA/'policy.json').read_text())==json.loads((prev.DATA/'policy.json').read_text())
        branch(path)
    for p in 'ABCD':
        print('verified',p,len(replay(p)),flush=True)


if __name__=='__main__':
    collect(Path(sys.argv[1]))
