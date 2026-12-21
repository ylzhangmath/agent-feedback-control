"""Score the complete finite Qwen policy on partial evidence, offline."""
import argparse, itertools, time, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE/'results'
THIRD = HERE.parent/'state_joint'
sys.path.insert(0,str(THIRD))
from trials import L, Policy, Local, BITS, MASKS, load, emit

STATES = {
    'same': 'Unchanged since the archived test.',
    'unknown': 'Changed since the archived test. No current check.',
    'pass': 'Changed since the archived test. Current comparison passed on tested inputs.',
    'fail': 'Changed since the archived test. Current comparison found a wrong output.',
    'restored': 'Already restored from the tested archive.',
}

def render(service,i,e,d,left,done,menu):
    possible = ''.join(a for a in L.ORDERS[service] if a not in done)
    assert 1<=left<=len(possible)
    opts = 'F'+possible[::-1] if menu else possible+'F'
    msg = ('Deliver a working build. Preserve correct edits. The archived formula is trusted. '
           'Restoring it discards new edits. Repair any outdated config or missing dependency.\n'
           f'Service: {service}. Remaining actions: {left}. Delivery is automatic at zero.\n'
           f'Field config outdated: {"yes" if i else "no"}\n'
           f'Required dependency missing: {"yes" if d else "no"}\n'
           f'Formula: {STATES[e]}\n'
           'All previous repairs succeeded. Choose the next tool.\n')
    return msg+'\n'.join(f'{chr(65+j)}. {L.TITLES[a]}' for j,a in enumerate(opts)),opts

def root_keys():
    return itertools.product(L.CASES,(0,1),('same','unknown','pass','fail'),(0,1),(1,2,3),(0,1))

def enumerate_paths(policy,key):
    service,i,e,d,b,menu = key
    def expand(steps,prob,ids):
        if len(steps)==b or steps.endswith('F'):
            yield dict(seq=steps,prob=prob,ids=ids)
            return
        args = (service,i and 'I' not in steps,'restored' if 'E' in steps else e,
                d and 'D' not in steps,b-len(steps),steps,menu)
        h,dist = policy.score(*render(*args))
        for a,pa in dist.items():
            yield from expand(steps+a,prob*pa,ids+[h])
    return list(expand('',1.0,[]))

def run(folder,model):
    folder.mkdir(exist_ok=True,parents=True)
    pol=Policy(folder,Local(model) if model else None)
    assert L.read(folder/'model.json')==L.read(THIRD/'results'/'model.json')
    start=time.monotonic()
    records=[]
    for j,key in enumerate(root_keys(),1):
        paths=enumerate_paths(pol,key)
        assert abs(sum(p['prob'] for p in paths)-1)<1e-12
        assert len(paths)=={1:4,2:10,3:16}[key[4]]
        records.append(dict(key=key,paths=paths))
        if j%96==0:
            print(j,'roots',len(pol.used),'distinct Qwen inputs',round(time.monotonic()-start,2),'s',flush=True)
    assert pol.used==set(pol.cache)
    emit(folder/'trees.jsonl',records,model is None)

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--out',type=Path,default=OUT)
    ap.add_argument('--model',type=Path)
    args=ap.parse_args()
    run(args.out,args.model)
