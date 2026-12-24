"""Create projections without any R26 trial data. No future prompt, seed, or answer key."""
from branch26 import a,ar,proposal,receipt
from prefix25 import features as frozen
import numpy as np

S='progress left cap'
B=S+' need slack inv_need last_item no_spare low_spare'
L=B+' required small'
GRAPH='depth width blocked conflicts integrate'
PACE='plus minus plus10 minus10'
ABILITY=PACE+' clear'
BOTH=L+' '+GRAPH+' '+ABILITY
WHITE='correct_p proposed_p prior_p10'
ACTION='reopen error_write inspect wait_possible new_ids loses_ids'
MODELS={
 'simple':S,'room':B,'hard':B,'load':L,'graph':L+' '+GRAPH,
 'pace':L+' '+PACE,'ability':L+' '+ABILITY,'joint':BOTH,
 'no_walk':BOTH.replace(' clear',''),'white':BOTH+' '+WHITE,
 'action':BOTH+' '+ACTION,'all':BOTH+' '+WHITE+' '+ACTION
}


def walk(n,m,p,q):
    """IID approximation. Correct one, reopen one, or idle. Zero is absorbing."""
    assert min(n,m,p,q)>=0 and p+q<=1
    if n==0:
        return 1.
    prob=np.zeros(n+m+1)
    prob[n]=1.
    for _ in range(m):
        out=prob*(1.-p-q)
        out[0]=prob[0]
        out[:-1]+=p*prob[1:]
        out[2:]+=q*prob[1:-1]
        prob=out
    return float(prob[0])


def remaining(graph,marks,events,fix,prior,b):
    good=set()
    conflict=set()
    for desc,reply in events:
        name=desc.split()[1].split('=')[0]
        receipt(good,desc,reply)
        if reply=='conflict':
            conflict.add(name)
        elif reply in ('accepted','removed'):
            conflict.discard(name)
    assert fix not in good
    good.add(fix)
    conflict.discard(fix)
    d=[]
    width=integrate=0
    for i,(name,parents) in enumerate(graph):
        up=max([d[j] for j in parents],default=0)
        gap=int(name not in good)
        d.append(up+gap)
        width+=int(gap and not up)
        integrate+=int(gap and i in marks)
    n=len(graph)-len(good)
    m=b-1
    assert 0<=n<=m
    def rates(xs):
        return tuple((sum(y==op for x,y in xs)+.5)/(len(xs)+1.5)
                     for op in ['accepted','removed'])
    plus,minus=rates(events)
    plus10,minus10=rates(events[-10:])
    return dict(n=n,m=m,required=n/max(1,m),small=int(n<=2),depth=max(d),
                width=width,blocked=n-width,conflicts=len(conflict),integrate=integrate,
                plus=plus,minus=minus,plus10=plus10,minus10=minus10,
                clear=walk(n,m,plus,minus),prior_p10=float(np.mean(prior[-10:])))


def features():
    xs=frozen()
    index={x['root']:x for x in xs}
    trunks={v['key']:v['events'] for v in ar.lines('trunk')}
    for w in ar.jobs():
        past=[]
        graph=[(x[0],x[1]) for x in w.nodes]
        for row in trunks[w.key]:
            card=w.prompt()
            fix=proposal(card)[0]
            key=w.key+'/'+str(w.t)
            if key in index:
                x=index.pop(key)
                assert fix is not None and fix!=row[3]
                area=remaining(graph,w.marks,w.events,x['candidate'].split()[1].split('=')[0],
                               past,x['left'])
                assert area['n']==x['need']-1 and area['m']-area['n']==x['slack']
                assert x['wait_possible']==int(x['slack']>x['reopen'])
                x.update(area)
            assert fix is not None
            past.append(a.distribution(row[2])[fix])
            ar.restore(w,row)
    assert not index and len(xs)==160
    return xs


if __name__=='__main__':
    print(len(features()),'prefixes',len(MODELS),'predefined projections')
