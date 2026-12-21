"""Real file operations on round-two snapshots. Only zero-signal model prompts."""
from pathlib import Path
import argparse, itertools, json, math, tempfile, sys, time
HERE = Path(__file__).resolve().parent
PREV = HERE.parent/'state_branches'
sys.path.insert(0, str(PREV))
import lab as L
from policy import Policy, Local
from order_check import rotate

OUT = HERE/'results'
OLD = PREV/'results'
BITS, MASKS = L.BITS, L.MASKS
SUITES = ('original', 'cross', 'keep')
MENUS = (0,3)

def load(path):
    return [json.loads(s) for s in path.read_text().splitlines()]

def emit(path, rows, verify):
    data = ''.join(L.pack(z)+'\n' for z in rows)
    if verify:
        assert data == path.read_text(), path
    else:
        path.write_text(data)

def checkpoints(root):
    orig = load(OLD/'checkpoints.jsonl')
    old = {r['id']:r for r in orig}
    assert len(old)==48 and all(L.sha(L.pack(r['snapshot']))==r['id'] for r in orig)
    for r in orig:
        if r['scene']!='clean':
            continue
        snap = r['snapshot']
        p = root/snap['service']
        for i,e,d in itertools.product(('', 'I'), ('','E','R'), ('','D')):
            L.restore(p,snap['files'])
            for flag in i+e+d:
                L.perturb(p, 'refactor' if flag=='R' else flag)
            src = L.files(p)
            cp = dict(snap,files=src)
            digest = L.sha(L.pack(cp))
            name = i+e+d or 'clean'
            approved = L.sha(src['calc.py']) if e=='R' else ''
            flags = L.measure(p)
            assert flags=={'I':bool(i),'E':bool(e),'D':bool(d)}
            if digest in old:
                assert old[digest]['scene']==('refactor' if name=='R' else name)
                assert cp==old[digest]['snapshot']
            yield dict(id=digest,snapshot=cp,scene=name,original=digest in old,
                       approved=approved,signals=flags)

def diagnostic(receipt):
    # No scenario lookup, just the result made public by the tool.
    if receipt.startswith('Diagnostic passed'):
        return 'OK'
    if 'missing dependency' in receipt:
        return 'missing'
    expected,actual = receipt.split('Expected ')[1].rstrip('.').split('. Actual ')
    a,b = json.loads(expected),json.loads(actual)
    fa, = set(a)-{'unit'}
    fb, = set(b)-{'unit'}
    assert a['unit']==b['unit']
    return ('field' if fa!=fb else '')+('value' if a[fa]!=b[fb] else '')

def terminal(p,job):
    final = L.files(p)
    ok = int(L.grade(p))
    undo = int(bool(job['approved']) and L.sha(final['calc.py'])!=job['approved'])
    return dict(ok=ok,undo=undo,keep=ok*(1-undo),final=L.sha(L.pack(final)))

def execute_sets(root,job):
    snap = job['snapshot']
    p = root/snap['service']
    L.restore(p,snap['files'])
    t = L.act(p,'T')
    assert L.files(p)==snap['files']
    paths = {}
    for repairs in MASKS:
        L.restore(p,snap['files'])
        for a in repairs.strip('-'):
            L.act(p,a)
        paths[repairs] = terminal(p,job)
    return dict(id=job['id'],service=p.name,scene=job['scene'],original=job['original'],
                signals=job['signals'],receipt=t,diag=diagnostic(t),paths=paths)

def render(cp,shift,history):
    fn = rotate(shift) if shift else L.prompt
    if not history:
        return fn(cp,{},'-')
    if len(history)==1:
        return fn(cp,{},'-',*history[0])
    assert len(history)==2 and cp['budget']==3
    base = L.prompt(cp,{},'-')[0].split('Remaining actions:')[0]
    for a,receipt in history:
        base+=f'Action taken: {L.TITLES[a]}. Result: {receipt}\n'
    base+='Remaining actions: 1. Delivery is automatic when time runs out.\n'
    choices = ''.join(a for a in cp['order'] if a not in dict(history))
    choices = 'F'+choices if shift else choices+'F'
    return base+'\n'.join(f'{chr(65+j)}. {L.TITLES[a]}' for j,a in enumerate(choices)),choices

def tree(root,job,truth,b,shift,pol):
    cp = dict(job['snapshot'],budget=b)
    p = root/cp['service']
    paths = []
    def walk(src,history,prob,ids):
        h,dist = pol.score(*render(cp,shift,history))
        ids = ids+[h]
        for a,pr in dist.items():
            L.restore(p,src)
            receipt = L.act(p,a)
            if a=='T':
                assert not history and receipt==truth['receipt']
            steps = history+[(a,receipt)]
            if len(steps)==b or a=='F':
                seq = ''.join(k for k,_ in steps)
                repairs = ''.join(c for c in BITS if c in seq) or '-'
                result = terminal(p,job)
                assert result==truth['paths'][repairs]
                paths.append(dict(actions=seq,prob=prob*pr,decisions=ids,**result))
            else:
                walk(L.files(p),steps,prob*pr,ids)
    walk(cp['files'],[],1.,[])
    assert math.isclose(math.fsum(x['prob'] for x in paths),1.,abs_tol=1e-12)
    assert len(paths)==len(set(x['actions'] for x in paths))=={1:5,2:14,3:26}[b]
    return dict(id=job['id'],budget=b,shift=shift,paths=paths)

def previous(b,shift):
    path = OLD/'order'/f'b{b}_shift{shift}.jsonl' if shift else OLD/f'branches_{b}.jsonl'
    return {r['snapshot']:r for r in load(path) if r['mask']=='-'}

def run(dest,model):
    dest.mkdir(exist_ok=True,parents=True)
    verify = model is None
    start = time.monotonic()
    pol = Policy(dest,Local(model) if model else None)
    for f in (OLD,OLD/'order'):
        assert L.read(f/'model.json')==L.read(dest/'model.json')
        pol.cache.update(Policy(f).cache)
    with tempfile.TemporaryDirectory(prefix='afc3_') as tmp:
        root = Path(tmp)
        jobs = list(checkpoints(root))
        assert len(set(j['id'] for j in jobs))==72 and sum(j['original'] for j in jobs)==48
        emit(dest/'snapshots.jsonl',jobs,verify)
        rows = [execute_sets(root,j) for j in jobs]
        emit(dest/'outcomes.jsonl',rows,verify)
        print('Snapshots and 576 repair sets ready',flush=True)
        count,checked = 0,0
        for b,shift in itertools.product((3,2,1),MENUS):
            prev = previous(b,shift) if b<3 else {}
            records = []
            for job,truth in zip(jobs,rows):
                r = tree(root,job,truth,b,shift,pol)
                if b<3 and job['original']:
                    other = prev[job['id']]
                    assert other['signals']==job['signals']
                    def digest(z):
                        return sorted((v['actions'],v['prob'],v['ok'],v['final']) for v in z['paths'])
                    assert digest(r)==digest(other)
                    checked+=len(r['paths'])
                records.append(r)
                count+=len(r['paths'])
            emit(dest/f'b{b}_m{shift}.jsonl',records,verify)
            print(f'B={b} menu={shift} after {time.monotonic()-start:.1f}s, cumulative {len(pol.used)} inputs',flush=True)
    assert checked==1824
    fresh = set(Policy(dest).cache)
    assert fresh<=pol.used and len(fresh)>0
    print('paths',count,'exact matches with previous',checked,'new scores',len(fresh),'reused',len(pol.used-fresh))

if __name__=='__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--model',type=Path)
    ap.add_argument('--out',type=Path,default=OUT)
    args = ap.parse_args()
    run(args.out,args.model)
