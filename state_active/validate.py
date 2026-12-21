"""Independent policy checks and physical closed-loop replay for the main controller."""
import csv, json, sys, subprocess, argparse, tempfile
from math import isclose,fsum
from pathlib import Path
from collections import Counter
from fixtures import OUT,DOMAIN,L,load,dataset,jobs,calc,compile_file,grade,integrity
from controller import Controller,prior_profiles,risk
from study import evaluate
from recommend import suggest
from agent import Policy
from policy import probabilities

def table(name):
    with (OUT/(name+'.csv')).open() as f:
        return list(csv.DictReader(f))

def close(x,y):
    assert isclose(float(x),float(y),rel_tol=1e-9,abs_tol=1e-10),(x,y)

def independent():
    # For noiseless comparisons with one-sided errors, optimal stopping on an all-pass
    # branch is the envelope of these plans. One check covers at most 4/6 errors,
    # two cover at most 5/6, and three can cover all 6. Earliest detections reduce costs.
    for row in table('frontier'):
        b=int(row['budget'])
        p=int(row['prior'])/100
        candidates=[1-p,1.2*p-.24,.98-.36*p,.96-(.20-.02*2/3)*p,.94-.01*p]
        close(row['net'],max(candidates[:min(b+1,5)]))
    for z in table('prior_shift'):
        assert float(z['regret_pp'])>=-1e-9
    witness=table('witness')
    opt={x:{int(r['probe']) for r in witness if int(r['passed'])==x and int(r['optimal'])} for x in (39,97)}
    assert opt=={39:{98,107},97:{71}}
    for z in witness:close(z['p'],1/3)
    assert all(float(r['net'])<=float(r['optimum'])+1e-10 for r in table('worker'))
    assert all(float(r['net'])>=-1 for r in table('primary'))
    for z in table('noise_tree'):
        close(z['estimated_p'],z['true_p'])
    print('594 price-fixed initial values and equal-risk counterexample verified')

def verify_data(data):
    known=dataset(data)
    changed=[r for r in known if r['bad']]
    # Independent maximum coverage by one or two inputs on the 144 old faulty trials.
    supports={x:frozenset(i for i,r in enumerate(changed) if x in r['hits']) for x in DOMAIN}
    close(max(map(len,supports.values()))/len(changed),4/6)
    close(max(len(a|b) for a in supports.values() for b in supports.values())/len(changed),5/6)
    assert len(supports[71]|supports[2]|supports[96])==len(changed)
    ctrl=Controller(prior_profiles(known))
    for b in range(7):
        close(evaluate(known,ctrl,50,b,'optimal')['net'],ctrl.solve(ctrl.initial,b).value)
    assert suggest(ctrl,2,[(39,False)])['recommendation']=='test 98'
    assert suggest(ctrl,2,[(97,False)])['recommendation']=='test 71'
    log=load(OUT/'rollouts.jsonl')
    ref={r['id']:r for r in known}
    for z in log:
        r=ref[z['id']]
        assert len(z['history'])+len(z['repairs'].strip('-'))<=z['budget']
        for x,alarm in z['history']:
            assert x in DOMAIN and alarm==(x in r['hits'])
        outcome=r['paths'][z['repairs']]
        close(z['success'],outcome['keep'])
        close(z['net'],outcome['keep']-len(z['history'])*.02-.04*('E' in z['repairs'])-.20*outcome['undo'])
    counts=Counter()
    for z in log:counts[(z['scope'],z['budget'],z['method'])]+=z['weight']
    assert len(counts)==84
    for n in counts.values():close(n,1)
    print(len(log),'replayed logs; physical outcomes and caps matched')

def online(data):
    model=Controller(prior_profiles(dataset(data)))
    seen=0
    with tempfile.TemporaryDirectory(prefix='afc5_closed_loop_') as tmp:
        for j,r in zip(jobs(),data):
            assert j['id']==r['id']
            p=Path(tmp)/r['service']
            for b in range(7):
                L.restore(p,j['snapshot']['files'])
                flags=L.measure(p)
                needed=''.join(k for k in 'ID' if flags[k])
                actions=''
                history=[]
                if b>=len(needed):
                    for k in needed:
                        L.act(p,k)
                        actions+=k
                    if flags['E']:
                        while True:
                            left=b-len(actions)-len(history)
                            choice=suggest(model,left,history)['recommendation']
                            if choice.startswith('test '):
                                x=int(choice.split()[1])
                                answer=calc(p)(x)!=compile_file(p,'tested.py')(x)
                                history.append((x,answer))
                                continue
                            if choice=='restore':
                                L.act(p,'E')
                                actions+='E'
                            break
                result=grade(p,j['protected'])
                mask=''.join(k for k in 'IED' if k in actions) or '-'
                assert result==r['paths'][mask] and len(actions)+len(history)<=b
                from study import rollout
                z=rollout(r,model,b,'optimal','overall')
                assert z['history']==history and z['repairs']==mask
                seen+=1
    print(seen,'live file decision paths matched the decomposed estimator')

def model_check():
    pol=Policy(OUT)
    logs=load(OUT/'choices.jsonl')
    assert len(pol.cache)==212 and set(pol.cache)=={r['decision'] for r in logs}
    for z in logs:
        v=pol.cache[z['decision']]
        assert 'Service:' not in v['text']
        assert ('Score ' in v['text'])==bool(z['values'])
        assert ('T' in v['choices'])==(z['test'] is not None)
        close(sum(probabilities(v['logits'])),1.)
    print('Qwen menu, score visibility and legal support checked')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--full',action='store_true')
    a=ap.parse_args()
    integrity()
    data=load(OUT/'trials.jsonl')
    independent()
    verify_data(data)
    model_check()
    if a.full:
        online(data)
        for module,args in [('fixtures',['--check']),('study',['--check']),('sensitivity',['--check']),('worker',[])]:
            subprocess.run([sys.executable,'-B',str(OUT.parent/(module+'.py')),*args],check=True,stdout=subprocess.DEVNULL)
            print('Byte match:',module)
