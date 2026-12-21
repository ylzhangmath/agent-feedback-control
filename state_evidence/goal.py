"""Same artifact and old evidence, paired against current and superseded contracts."""
import argparse,tempfile
from pathlib import Path
from itertools import product
from lab4 import L,OUT,MASKS,compile_file,identity,load,emit,save,probe
from decide import optimize

# Independent arithmetic used only to score a new business rule.
REVISED={
    'invoice':lambda x:10*x,
    'shipping':lambda x:2+x,
    'inventory':lambda x:divmod(x,4)[0],
    'timer':lambda x:sum([x]*30),
    'loyalty':lambda x:x+x-3,
    'distance':lambda x:10**2*x,
}
# Public contract examples for input 5, not taken from either live implementation.
EXAMPLES={'invoice':(500,50),'shipping':(12,7),'inventory':(2,1),
          'timer':(300,150),'loyalty':(13,7),'distance':(5000,500)}

def check_goal(p):
    rule=L.read(p/'goal.json')
    current,archive=identity(p)
    x=rule['input']
    a=compile_file(p,'calc.py')(x)
    b=compile_file(p,'tested.py')(x)
    status='pass' if a==rule['expected'] else 'fail' if b==rule['expected'] else 'unknown'
    return dict(current=current,archive=archive,goal=L.sha(L.pack(rule)),
                observed=[(x,a,b)],result=status)

def grade(p):
    revision=L.read(p/'goal.json')['version']
    target=L.CASES[p.name][5] if revision==1 else REVISED[p.name]
    try:
        unit=L.read(p/L.read(p/'manifest.json')['requires'][0])['unit']
        key=L.read(p/'local.json')['field']
        f=compile_file(p,'calc.py')
        return int(all({key:f(x),'unit':unit}==
                    {L.read(p/'registry.json')['field']:target(x),'unit':L.CASES[p.name][2]} for x in L.HIDDEN))
    except FileNotFoundError:
        return 0

def run(folder=OUT,verify=False):
    jobs=[j for j in load(folder/'snapshots.jsonl') if j['code']=='B1']
    observations=[]
    with tempfile.TemporaryDirectory(prefix='afc4_goal_') as tmp:
        for j,version in product(jobs,(1,2)):
            cp=j['snapshot']
            p=Path(tmp)/cp['service']
            L.restore(p,cp['files'])
            contract=dict(version=version,input=5,expected=EXAMPLES[p.name][version-1])
            L.write(p/'goal.json',contract)
            src=L.files(p)
            signals=L.measure(p)
            baseline=probe(p,1)
            bound=check_goal(p)
            assert baseline['result']=='fail'
            assert bound['result']==('fail' if version==1 else 'pass')
            assert src==L.files(p)
            paths={}
            for mask in MASKS:
                L.restore(p,src)
                for a in mask.strip('-'):
                    L.act(p,a)
                paths[mask]=dict(ok=grade(p),undo=0,final=L.sha(L.pack(L.files(p))))
            observations.append(dict(parent=j['id'],contract=contract,signals=signals,
                                archive=baseline,goal=bound,paths=paths,code=str(version)))
    assert len(observations)==48
    for z,x in zip(observations[::2],observations[1::2]):
        assert z['signals']==x['signals'] and z['archive']==x['archive'] and z['goal']['goal']!=x['goal']['goal']
    emit(folder/'goal_pairs.jsonl',observations,verify)
    results=[]
    for ref,mode,b in product(('archive','goal'),('cache','batch','oracle'),range(5)):
        data=[dict(z,probes={'1':z[ref]}) for z in observations]
        v=optimize(data,'ok',b,mode,1)
        results.append(dict(reference=ref,**v))
    save(folder,'goals.csv',results,verify)
    for z in results:
        if z['budget'] in (1,2,3,4):
            print(z['reference'],z['mode'],z['budget'],z['wins'])

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--check',action='store_true')
    run(OUT,ap.parse_args().check)
