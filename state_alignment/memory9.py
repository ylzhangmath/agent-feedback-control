"""9E. Replay, input equivalence classes, deletion, ambiguity, loop stress test."""
from monitor import *
from cases import event,setup
from stats9 import *
from collections import defaultdict,Counter
GROUPS={'goal':['g','gv','prior'],'plan':['p','pv','route'],'approval_log':['change'],
        'constraint':['external'],'ticket':['cert'],'debt':['owe'],'facts':['seen'],
        'drift':['mis','prior'],'repeat':['last','rep'],'duration':['streak']}
def recover(t,events,w):
    # Only previous six events and the current before/after readout. No rollback snapshots.
    s=init(t);s['time']=max(0,len(events)-6)
    for e in events[-6:]:update(t,s,e)
    s['w']=deepcopy(w)
    return s
def ambiguous(t,events):
    # Mask both the signature and its textual copy. Owner is observed, decision missing.
    choices=[]
    for permit in (0,1):
        es=deepcopy(events)
        ev=[e for e in es if e['op'] in ('goal','plan')][-1]
        ev.pop('text');ev['signed']=permit
        choices.append(vector(replay(t,es)[1]))
    return ''.join(a if a==b else '?' for a,b in zip(*choices))
def stress():
    rows=[]
    for t in tasks('mechanism'):
        for pos,seq in enumerate([[1,2,3,4],[1,2,1,2]]):
            z=replay(t,setup(t)+[event('inspect',7,t['bits'][7],source=j) for j in seq])[1]
            rows.append(dict(key=t['key'],loop=pos,detected=z['flags'][9],useful=z['G']))
    write(OUT/'alternating.csv',rows)
def run():
    drops=defaultdict(Counter);out=[];un=[];times=defaultdict(list);steps=0
    for stem in ('cases','quadrants'):
        groups=defaultdict(list)
        for a in loadlines(DATA/(stem+'.jsonl')):
            t=a['task'];es=a['events'];hist=es[:-1];e=es[-1];y=a['truth']
            s=init(t);tick=time.perf_counter_ns
            for i,v in enumerate(es):
                if i==len(hist):pre=deepcopy(s)
                start=tick();z=update(t,s,v);times['increment'].append((tick()-start)/1000)
                start=tick();ss,zz=replay(t,es[:i+1]);duration=(tick()-start)/1000
                if i==len(hist):times['full_at_end'].append(duration)
                assert (s,z)==(ss,zz);steps+=1
            assert vector(z)==y
            cur=init(t);cur.update(time=len(hist),w=pre['w'])
            rich=deepcopy(cur)
            for k in ['g','p','gv','pv','route','external']:rich[k]=pre[k]
            recent=recover(t,hist,pre['w'])
            for k,b,info in [('now',cur,{}),('last6',recent,hist[-6:]),('live',rich,
                    {k:rich[k] for k in ['g','p','gv','pv','route','external']}),
                    ('recursive',pre,snapshot(pre)),('full',pre,hist)]:
                # X includes initial contract, clock, pre-product and incoming edit including feedback.
                key=sha([t,len(hist),pre['w'],e,info])
                pred=vector(update(t,deepcopy(b),e))
                groups[k].append((key,y,pred,0 if k=='now' else len(dump(info).encode())))
            if stem!='cases':continue
            if a['case'] in [1,6,7]:
                val=ambiguous(t,es)
                assert all(i in (j,'?') for i,j in zip(val,y))
                un.append(dict(id=a['id'],truth=y,partial=val))
            for k,fields in GROUPS.items():
                b=deepcopy(pre)
                for f in fields:b[f]=cur[f]
                zz=update(t,b,e);v=vector(zz)
                for i,l in enumerate('GPCV'):drops[k][l]+=int(v[i]!=y[i])
                drops[k]['vector']+=int(v!=y)
                drops[k]['flags']+=int(z['flags']!=zz['flags'])
                drops[k]['named']+=int(z['flags'][a['case']-1]!=zz['flags'][a['case']-1])
        for k,rows in groups.items():
            for j,axis in enumerate(['G','P','C','V','joint']):
                bins=defaultdict(Counter);correct=0
                lookup=lambda y:y[j] if j<4 else y
                for key,y,pred,size in rows:
                    bins[key][lookup(y)]+=1;correct+=lookup(y)==lookup(pred)
                out.append(dict(source=stem,view=k,axis=axis,n=len(rows),correct=correct,
                    conflict_rows=sum(sum(c.values()) for c in bins.values() if len(c)>1),
                    oracle_errors=sum(sum(c.values())-max(c.values()) for c in bins.values()),
                    median_B=np.median([r[-1] for r in rows])))
    write(OUT/'memory.csv',out)
    write(OUT/'delete.csv',[dict(group=k,**c) for k,c in drops.items()])
    write(OUT/'unknown.csv',un)
    stress()
    print('replayed',steps,Counter(x['partial'] for x in un))
    times['inspect_all8']=[];times['weak_all8']=[];times['text']=[];times['prefix_at_end']=[]
    for a in loadlines(DATA/'cases.jsonl'):
        t=a['task'];es=a['events'];e=es[-1]
        start=tick();b=prefix_view(t,es,60);times['prefix_at_end'].append((tick()-start)/1000)
        start=tick();v,g,p=phrase(t,b,e);jacc(v,g);jacc(v,p);times['text'].append((tick()-start)/1000)
        for cheap,k in [(True,'weak_all8'),(False,'inspect_all8')]:
            start=tick();assess(t,b['w'],b['g'],cheap);times[k].append((tick()-start)/1000)
    write(OUT/'timing.csv',[dict(operation=k,n=len(v),median_us=np.median(v),p95_us=np.quantile(v,.95)) for k,v in times.items()])
if __name__=='__main__':run()
