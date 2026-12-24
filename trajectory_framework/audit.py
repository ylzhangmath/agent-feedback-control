"""Cross-round evidence checks. Replay existing records only. No policy or branch execution."""
import sys,csv,copy
from pathlib import Path
ROOT=Path(__file__).resolve().parent
REPO=ROOT.parent
sys.path.insert(0,str(REPO/'state_warning'))
from source22 import jobs,live,DATA,a,replay
from unittest.mock import patch


def read(folder,name):
    with (REPO/folder/'results'/(name+'.csv')).open() as f:
        return list(csv.DictReader(f))


def screening():
    sub=read('state_decision','subgroups')
    for z in read('state_decision','gate'):
        if z['view'] not in ('first','all') or z['mode']!='seed' or z['target']!='terminal' or z['tolerance']!='0.1':
            continue
        ss=[v for v in sub if all(v[k]==z[k] for k in ['part','mode','view','target'])]
        assert sum(int(v['n']) for v in ss)==int(z['accepted'])
        big=[v for v in ss if int(v['runs'])>=10]
        use=sum(int(v['n']) for v in big)
        bad=sum(int(v['n']) for v in big if float(v['gap'])>.1)
        print(z['part'],z['view'],z['accepted'],z['coverage'],z['accepted_ece'],bad,use,round(bad/use,4))


def eligibility():
    # Verify the simulator can restore pre-existing checkpoints without testing any action.
    states=dict(jobs('A'))
    endpoints={}
    for run in replay('A'):
        endpoints[run[2]]=run[7][-1][1]
    seen=set()
    minima=[]
    with patch.object(live,'DATA',DATA):
        for rec in live.read('A'):
            key=rec['key']
            w=states.pop(key)
            for k,raw in enumerate(rec['events'],1):
                card,ev=live.incoming('A',w)
                same,done=live.act('A',w,card,ev,raw[2],raw[1])
                assert raw==same and done==(k==len(rec['events']))
                if k==10 and not done:
                    saved=copy.deepcopy(w)
                    assert saved.values is not w.values and saved.notes is not w.notes
                    assert saved.snapshot()==w.snapshot() and saved.t==k and saved.limit>k
                    assert saved.menu()==w.menu() and saved.nodes==w.nodes
                    assert len(set(saved.menu()))>=2
                    minima.append(len(set(saved.menu())))
                    seen.add(key)
            assert a.assess(w,w.snapshot())==endpoints[key]
    assert not states and len(seen)>=10
    print('A, replayable at k=10, min distinct choices',len(seen),min(minima))


def evidence():
    warnings=read('state_warning','alerts')
    for p,e,n,h,windows in [('A','budget',22,22,19),('A','failure',22,22,2),
                            ('B','errors',58,28,8),('C','regress',333,94,4)]:
        v,=[v for v in warnings if (v['part'],v['event'],v['model'],v['pct'])==(p,e,'joint','90')]
        assert [int(v[k]) for k in ('events','hits','action_hits')]==[n,h,windows]
    effects=read('state_transfer','effects')
    for target in ['G10','T','stall','regress']:
        good=set()
        transfer=set()
        for z in effects:
            if (z['role'],z['target'],z['contrast'],z['adequate'])!=('1',target,'history/simple','1'):
                continue
            if float(z['lo'])>.01:
                good.add(z['part'])
                change,=[v for v in effects if v['role']=='1' and v['part']==z['part']
                        and v['target']==target and v['contrast']=='retrain/zero']
                for v in read('state_transfer','risk'):
                    if v['part']==z['part'] and v['role']=='1' and v['target']==target and v['layer']=='history':
                        assert float(v['coverage'])>=.8
                if float(change['delta'])<=.01:
                    transfer.add(z['part'])
        print(target,'benefit',sorted(good),'transport',sorted(transfer))


if __name__=='__main__':
    screening()
    evidence()
    eligibility()
