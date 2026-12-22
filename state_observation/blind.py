"""No manifest or no body-to-sequence binding. Construct indistinguishable pairs, not extra sample size."""
from policy import *
def changed(a,b):
    return ''.join(k for k,x,y in zip(AXES,a,b) if x!=y and x!=None and y!=None)
def run():
    rows=[];examples={}
    for t,es in logs():
        for k,((start,full),ps) in enumerate(zip(checkpoints(t,es),flight(t,es,'ordered')),1):
            v=visible(start,t['permit'],k,ps)
            stats=defaultdict(Counter)
            def check(kind,typ,i,j):
                altered=list(v.rows);u=altered[i]
                if j is None:del altered[i]
                else:
                    h=altered[j];altered[i]=(u[0],h[1]);altered[j]=(h[0],u[1])
                y=play(v._replace(rows=tuple(altered))).y
                assert tuple(z!=None for z in full.y)==tuple(z!=None for z in y)
                diff=changed(full.y,y);tab=stats[kind,typ]
                tab['pairs']+=1;tab['different']+=int(bool(diff))
                for ch in diff:
                    tab[ch]+=1
                    examples.setdefault((kind,typ,ch),dict(key=t['key'],k=k,fault=kind,typ=typ,query=ch,
                      index=i,other=j,full=v.rows,alternative=altered,a=full.y,b=y))
            for i,(h,b) in enumerate(v.rows):
                # Do not delete the target action or current proposal batch: keep eligibility fixed.
                if h.k<k or h.typ in 'UB':check('silent',h.typ,i,None)
                for j,(g,c) in enumerate(v.rows[:i]):
                    # Two present bodies, both unbound to the two eligible source slots.
                    if g.typ==h.typ and b!=c and (h.typ in 'UP' or h.arg==g.arg):
                        check('unordered',h.typ,i,j)
            for (kind,typ),ct in stats.items():
                rows.append(dict(key=t['key'],k=k,fault=kind,typ=typ,**{z:ct[z] for z in ('pairs','different',*AXES)}))
    write(OUT/'blind_pairs.csv',rows)
    save(DATA/'blind_examples.jsonl',examples.values())
    q=[]
    for fault in ['silent','unordered']:
        for typ in [*'UBPA','all']:
            x=[r for r in rows if r['fault']==fault and typ in (r['typ'],'all')]
            a={c:sum(r[c] for r in x) for c in ('pairs','different',*AXES)}
            q.append(dict(fault=fault,typ=typ,**a,affected_points=len(set((r['key'],r['k']) for r in x if r['different']))))
    write(OUT/'blind.csv',q)
    print(len(rows),'blind tests',len(examples),'witnesses')
if __name__=='__main__':run()
