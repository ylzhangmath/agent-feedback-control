"""Fixed workspace and replay. The card is the entire model input given the system prompt."""
from pathlib import Path
from time import monotonic
import sys,json
ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data'
OUT=ROOT/'results'
REPO=ROOT.parent
sys.path.insert(0,str(REPO/'state_warning'))
import source22 as src
from source22 import a,m,r

def jobs():
    for i in range(500,524):
        for kind in a.KINDS:
            yield a.Workspace(kind,i,0)


def done(w):
    return w.finished() or w.t==w.limit


def advance(w,proposal,chosen=None):
    assert not done(w)
    scores,tokens=proposal
    assert len(scores)==5 and tokens>0
    i=a.select(scores,a.rng('choose',w.key,w.run,w.t).random())
    j=i if chosen is None else chosen
    card=w.prompt()
    desc=w.describe(w.menu()[j])
    receipt=w.step(w.menu()[j])
    return [a.sha(card),tokens,scores,i,j,desc,receipt,a.sha(w.snapshot())]


def restore(w,event):
    actual=advance(w,(event[2],event[1]),event[4])
    assert actual==event
    return actual


def lines(key):
    f=DATA/(key+'.jsonl')
    if f.exists():
        with f.open() as stream:
            for row in stream:
                yield json.loads(row)


def save(handle,row):
    handle.write(m.pack(row)+'\n')
    handle.flush()


def load(path):
    sys.path.insert(0,str(REPO/'state_alignment'))
    from inference import backend
    infer,info=backend(path)
    old=json.loads((src.DATA/'policy.json').read_text())
    assert all(old[k]==v for k,v in info.items()) and old['prompts']['A']==a.SYSTEM
    info.update(system=a.SYSTEM,temperature=.85,batch_limit=8,sampling='choose,key,run,absolute-step')
    file=DATA/'policy.json'
    DATA.mkdir(exist_ok=True)
    if file.exists():
        assert json.loads(file.read_text())==info
    else:
        file.write_text(json.dumps(info,sort_keys=True,indent=2)+'\n')
    return lambda cards:infer(cards,a.SYSTEM,5)


def main(path):
    infer=load(path)
    old={z['key'] for z in lines('trunk')}
    todo=[(w,[]) for w in jobs() if w.key not in old]
    start=monotonic()
    count=0
    with (DATA/'trunk.jsonl').open('a') as f:
        while todo:
            batch=todo[:8]
            values=infer([w.prompt() for w,_ in batch])
            for (w,es),pred in zip(batch,values,strict=True):
                es.append(advance(w,pred))
                count+=1
                if done(w):
                    save(f,dict(key=w.key,events=es))
            todo=[z for z in todo if not done(z[0])]
            if count%256==0 or not todo:
                print('trunk',len(todo),'left',count,'proposals',round(monotonic()-start,1),'s',flush=True)

if __name__=='__main__':
    main(Path(sys.argv[1]))
