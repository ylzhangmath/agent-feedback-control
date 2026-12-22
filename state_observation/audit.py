"""Independent checks for supplemental tables and a search for insufficient decision summaries."""
from check12 import alternative
from policy import *
def run():
    base=[r for r in read('trace') if r['profile']=='mixed']
    cost={(r['key'],int(r['k'])):r for r in read('payments') if r['profile']=='mixed'}
    seed=read('transport_seeds')[0]
    assert int(seed['known'])==sum('?' not in r['direct'] for r in base)
    assert int(seed['spent'])==sum(int(r['worst_spent']) for r in cost.values())
    for r in read('ablation_paths'):
        assert all(x in ('?',y) for x,y in zip(r['after'],r['truth']))
        if r['mode']=='receipts':assert r['unsafe']=='0'
        if r['mode'].startswith('GLW'):assert r['risk_O']=='0'
    late=read('early_paths')
    assert all(int(r['ticks'])<=int(r['cap']) and int(r['paid'])<=int(r['worst']) for r in late)
    fixed={(r['key'],r['k']):r for r in read('wait_paths') if r['wait']=='0'}
    for r in late:
        if r['cap']=='0':
            assert all(r[c]==fixed[r['key'],r['k']][c] for c in ('path','after','worst'))
    examples=list(loadlines(DATA/'snapshot_pairs.jsonl'))
    checks=0;tables=defaultdict(list);records=[]
    for t,es in logs():
        for k,((start,full),ps) in enumerate(zip(checkpoints(t,es),flight(t,es,'mixed')),1):
            z=cost[t['key'],k]
            if z['need']=='0':continue
            obs=visible(start,t['permit'],k,ps);K=Knowledge(obs)
            for ex in examples:
                if (ex['key'],ex['k'])!=(t['key'],k):continue
                for v,labels in zip(ex['fills'],ex['labels']):
                    alt=play(obs,v)
                    alternative(t,es,obs,K.gaps,v)
                    assert list(alt.y)==labels
                    reply=v+[alt.goal,alt.plan,alt.product]
                    assert dump({x:reply[K.names.index(x)] for x in ex['held']})==dump(ex['held'])
                    checks+=1
            # Construct all first query prices after optimal continuation, independent of any tie-break.
            s=Solver(K);q={}
            for i,name in enumerate(s.names):
                if i==s.all:q[name]=s.cost[i]
                else:
                    children=K.split(K.root,i)
                    if len(children)>1:q[name]=s.cost[i]+max(s.opt(a)[0] for a in children)
            w=min(q.values())
            assert w==int(z['worst'])
            best=sorted(a for a,v in q.items() if v==w)
            assert z['worst_path'].split('/')[0] in best
            counts=Counter(symbols(y) for y in K.y)
            row=dict(key=t['key'],k=k,gaps='|'.join(h.name() for h in K.gaps),labels=dump(counts),
                     worst=w,first='|'.join(best),alternatives=dump(q))
            tables[k,row['gaps'],row['labels']].append(row)
            records.append(row)
    assert checks==4
    write(OUT/'choices.csv',records)
    groups=[rows for rows in tables.values() if len(rows)>1]
    conflict=[(x,y) for rows in groups for x,y in itertools.combinations(rows,2)
              if set(x['first'].split('|')).isdisjoint(y['first'].split('|'))]
    print('checks',checks,'redundant combinations',sum(2**r['direct'].count('?')>int(r['labels']) for r in base))
    print('same step, gaps and histograms',len(groups),'pairs without shared optimal query',len(conflict))
    print(conflict[:1])
if __name__=='__main__':run()
