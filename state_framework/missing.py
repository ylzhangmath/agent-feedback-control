"""Field-wise identification. Counterfactual explanations are sets, without a probability model."""
import itertools
from time import perf_counter_ns
from collections import Counter
import runs as r
from runs import m,feed

FIELDS=['M1','M2','M3','M4','M5','M6','D03','D04','D15']
COMMON=['M1','M2','M3','M5','D15']


def snap(g,w):
    return {i for i,b in enumerate(g) if b==w[i]}


def complete(inp,values):
    it=iter(values)
    pairs=[(h,b if b is not None else next(it,None)) for h,b in inp.rows]
    prev=[(h,b) for h,b in pairs if h.k!=inp.k]
    state=feed.play(inp._replace(rows=prev)).state if prev else inp.start
    current=[(h,b) for h,b in pairs if h.k==inp.k]
    assert current[-1][0].typ=='A'
    out=feed.play(inp._replace(start=state,rows=current))
    g=out.goal
    mid,cert=out.product
    op,j=current[-1][0].arg
    b=current[-1][1]
    w=out.state.product
    points=[snap(state.goal,state.product),snap(g,state.product),snap(g,mid),snap(g,w)]
    tag=('gain' if points[-1]-points[-2] else 'harm' if op=='write' and b!=g[j] else
         'prep' if op=='prepare' and (j,b) not in cert and b==g[j] else 'none')
    adhere,fit,legal=m.align(g,out.plan,inp.permit,[op,j,b,None],(j,b) in cert)
    assert fit==1-out.y[1]
    return dict(M1=tuple(sorted(points[-1])),M2=tuple(tuple(x) for pair in r.difference(points) for x in pair),
                M3=tag,M4=adhere,M5=fit,M6=legal,D03=out.y[0] if op=='write' else m.NA,
                D04=out.y[2] if out.y[2]!=None else m.NA,
                D15=tuple(i for i,x in enumerate(w) if x>=0 and x!=g[i]))


def infer(inp):
    domains=[h.options() for h,b in inp.rows if b is None]
    answers=[complete(inp,v) for v in itertools.product(*domains)]
    choices={name:{a[name] for a in answers} for name in FIELDS}
    one={k:next(iter(v)) if len(v)==1 else m.U for k,v in choices.items()}
    counts=list(map(len,choices['M1']))
    sets=list(map(set,choices['M1']))
    return one,dict(worlds=len(answers),gaps=len(domains),lo=min(counts),hi=max(counts),
                 yes=sorted(set.intersection(*sets)),maybe=sorted(set.union(*sets)))


def eval_c(gold,benchmark=None):
    for t,logs in feed.logs():
        checkpoints=list(feed.checkpoints(t,logs))
        for profile in ['ordered','shuffled','loss','delay','mixed']:
            for i,packets in enumerate(feed.flight(t,logs,profile),1):
                anchor,_=checkpoints[i-1]
                unordered=feed.visible(anchor,t['permit'],i,packets,arrival=True)
                inp=unordered._replace(rows=sorted(unordered.rows,key=lambda z:(z[0].k,'UBPA'.index(z[0].typ))))
                assert list(inp.rows)==list(feed.visible(anchor,t['permit'],i,packets).rows)
                start=perf_counter_ns()
                a,info=infer(inp)
                elapsed=perf_counter_ns()-start
                if benchmark is not None:
                    benchmark.append((profile,elapsed/1000,info['worlds'],len(m.pack(inp._replace(
                       start=inp.start._replace(cert=sorted(inp.start.cert)))).encode())))
                ref=gold[t['key'],i]
                assert set(info['yes'])<=set(ref['M1'])<=set(info['maybe'])
                assert info['lo']<=len(ref['M1'])<=info['hi']
                for k in FIELDS:
                    value=a[k]
                    expected=ref[k]
                    if k=='M2':
                        expected=[x for pair in expected for x in pair]
                    assert value==m.U or m.pack(value)==m.pack(expected),(t['key'],i,k,value,expected)
                if profile in ['ordered','shuffled']:
                    assert all(a[k]!=m.U for k in COMMON)
                # A deliberately unsound baseline: replay just the visible messages, assuming no gaps.
                skipped=feed.play(inp)
                assumed=snap(skipped.goal,skipped.state.product)
                yield dict(part='C',domain=ref['domain'],rid=t['key'],k=i,phase=ref['phase'],profile=profile,
                    **info,known=''.join('-' if a[k]==m.NA else '?' if a[k]==m.U else '1' for k in FIELDS),
                    joint=int(all(a[k]!=m.U for k in COMMON)),
                    all_applicable=int(m.U not in a.values()),skip_wrong=int(sorted(assumed)!=ref['M1']),
                    revision=int(i>1 and any(h.k<i and b is not None and
                       any(p.h==h and p.delivery==i for p in packets) for h,b in inp.rows)),
                    answer=a)


def eval_b():
    table=[]
    for part,domain,rid,cap,g,needs,permit,recs in r.b_runs():
        s=m.initial(g,needs,cap,permit)
        for i,(e,_,labels) in enumerate(recs,1):
            z=m.step(s,e)
            for mask in ['full','route','certificate','permit','all']:
                act=e['action'][:]
                if mask in ('route','all'):
                    act[-1]=None
                q=None if mask in ('permit','all') else permit
                ready=None if mask in ('certificate','all') else z['ready']
                y=m.align(s['g'],s['plan'],q,act,ready)
                for k,v in zip(['M4','M5','M6'],y):
                    assert v==m.U or v==z[k]
                table.append(dict(part=part,domain=domain,rid=rid,k=i,phase=r.phase(i,cap),
                      profile=mask,known=''.join('-' if x==m.NA else '?' if x==m.U else '1' for x in y)))
    return table


def report(rows,fields):
    for names in [('part','profile'),('part','profile','phase'),('part','profile','domain')]:
        for tags,rs in r.groups(rows,*names):
            flags=[s['known'] for s in rs]
            for k in fields+['joint','all_applicable']:
                if k in fields:
                    j=fields.index(k)
                    n=sum(x[j]!='-' for x in flags)
                    seen=sum(x[j]=='1' for x in flags)
                else:
                    n=len(rs)
                    if k=='joint' and tags['part']=='C':
                        seen=sum(x['joint'] for x in rs)
                    elif k=='joint':
                        continue
                    else:
                        seen=sum('?' not in x for x in flags)
                yield dict(**{**dict(domain='all',phase='all'),**tags},field=k,n=n,
                     identified=seen,unknown=n-seen,coverage=r.frac(seen,n),known_wrong=0)


def run(closed,benchmark=None):
    rows=list(eval_c({(x['rid'],x['k']):x for x in closed if x['part']=='C'},benchmark))
    r.save(r.DATA/'visibility.jsonl.gz',rows)
    r.table('visibility',list(report(rows,FIELDS))+list(report(eval_b(),['M4','M5','M6'])))
    sums=[]
    for tags,rs in r.groups(rows,'profile'):
        sums.append(dict(**tags,n=len(rs),missing=sum(x['gaps']>0 for x in rs),
          joint=sum(x['joint'] for x in rs),all_applicable=sum(x['all_applicable'] for x in rs),
          narrow=sum(x['lo']==x['hi'] for x in rs),
          ambiguous_ids=sum(x['yes']!=x['maybe'] for x in rs),mean_width=r.frac(sum(x['hi']-x['lo'] for x in rs),len(rs)),
          skip_wrong=sum(x['skip_wrong'] for x in rs),late=sum(x['revision'] for x in rs),
          worlds=sum(x['worlds'] for x in rs),max_worlds=max(x['worlds'] for x in rs)))
    r.table('channels',sums)
    return rows


if __name__=='__main__':
    run(r.all_rows())
