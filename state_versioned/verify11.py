"""Independent check of reachability witnesses, reduction counts, views and archived observations."""
from monitor11 import *
from automaton import graph,initial
import csv,gzip
def read(name):
    with (OUT/(name+'.csv')).open() as f:return list(csv.DictReader(f))
def direct(path,n):
    goal=0;history={0};writes=[];previous=None
    for actor,b in path:
        if actor<0:
            if goal!=b:previous=goal;goal=b;history.add(b);writes=[]
            continue
        personal=[v for a,v in writes if actor==a]
        d0=bool(previous!=None and writes and writes[-1][1]==b and b!=goal)
        d=bool(personal and personal[-1]==b and b!=goal and b in history)
        out=tuple(map(int,(d0,d0 and b in history,d,d and b==previous)))
        writes.append((actor,b))
    return out
def audit():
    verify();count=0
    for m in [2,3,4]:
        for n in [1,2]:
            states,alpha,dest,out,paths=graph(m,n)
            for i,path in enumerate(paths):
                for j,e in enumerate(alpha):
                    if e[0]>=0:
                        assert direct(path+[e],n)==out[i][j]
                        count+=1
    for x in loadlines(DATA/'witnesses.jsonl'):
        j=['D0','team','D','previous'].index(x['query'])
        for lab in ('a','b'):assert direct(x[lab]+[x['event']],x['n'])[j]==x['y'+lab]
        assert x['ya']!=x['yb']
    assert len(table())==5088
    minrows=read('minimum');scope=read('scope')
    assert len(minrows)==120 and len(scope)==30
    for r in scope:
        if r['monitor']=='both':
            a=next(q for q in minrows if q['query']=='D' and q['interface']==r['interface'] and q['modes']==r['modes'] and q['writers']=='2')
            assert r['recursive']==a['recursive']
        if r['monitor']=='A' and r['interface']=='GW':
            m=int(r['modes']);assert int(r['recursive'])==(m+1)*2**(m-2)
    assert all(r['recursive']=='3' for r in minrows if r['interface']=='GW' and r['query']=='D0')
    with gzip.open(DATA/'pairs.csv.gz','rt') as f:
        total=0;bins=defaultdict(lambda:[0]*5)
        for r in csv.DictReader(f):
            total+=1
            v=bins[r['m'],r['partial'],r['n']]
            for i,flag in enumerate([1,r['D'],r['O'],r['R'],r['coarse_error']]):v[i]+=int(flag)
        assert total==38016
    for a in read('factorial'):
        assert bins[a['modes'],a['partial'],a['writers']]==[int(a[k]) for k in ['n_rows','D','O','R','whole_g']]
        assert int(a['event_min'])==0
    assert all(int(a['distinct'])==2**int(a['depth']) and a['ledger_wrong']=='0' for a in read('layers'))
    assert len(read('budget'))==192
    for a in read('metrics'):
        assert int(a['n'])==sum(int(a[k]) for k in ['tp','fp','tn','fn','unknown'])
        if a['method'] in ('D','ledger','receipt','partial','abstain'):assert a['fp']==a['fn']=='0'
    w=read('writes');cases=read('rounds')
    assert len(cases)==1728 and len(w)==sum(int(r['A_writes'])+int(r['B_writes']) for r in read('runs'))
    assert sum(r['offered']=='1' for r in cases)==528
    assert all(int(r['R'])+int(r['O'])<=1 for r in cases)
    print(count,'one-step outputs checked, 120 minima, 30 scope tests, 38016 paired endpoints and replay tables OK')
if __name__=='__main__':audit()
