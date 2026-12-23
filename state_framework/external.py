"""Replay archived public traces. No intermediate pass labels are imputed."""
from collections import Counter
import runs as r
from runs import m
BASE=r.REPO/'state_trajectory/data'


def public(rows):
    # Equality within a run only. Scores are local observations, not passed IDs.
    for log in rows:
        if len(log['events'])<20:
            continue
        cap=log['cap']
        assert len(log['events'])<=cap
        s=None
        since=0
        bare=[]
        full=[]
        for i,v in enumerate(log['events'],1):
            a,b,_,bad,score=v[:5]
            prior=s
            s=score
            changed=prior is not None and s!=prior
            up=changed and s>prior
            loss=changed and s<prior
            since=0 if up else since+int(prior is not None)
            bare=(bare+[a])[-8:]
            full=[] if changed or prior is None else (full+[(a,b)])[-8:]
            act=m.period(bare)
            same=m.period(full)
            yield r.phase(i,cap),log['rid'],(1,int(up),int(loss),int(since>=5),
                int(act>0),int(same>0),int(same>1),int(act>0 and not same),int(bad),
                int(i==cap),int(since>=5 and same>0))


def tales():
    out=[]
    columns='n score_gain score_loss no_gain5 action_cycle paired_cycle longer_cycle action_only response_error at_limit stalled_cycle'.split()
    for name in ('alfworld','textworld','textworldexpress','scienceworld'):
        totals={k:[0]*len(columns) for k in ('early','middle','late')}
        ids={k:set() for k in totals}
        for p,rid,v in public(r.compressed(BASE/(name+'.jsonl.gz'))):
            ids[p].add(rid)
            totals[p]=[a+b for a,b in zip(totals[p],v)]
        for p in ('all',*totals):
            values=list(map(sum,zip(*totals.values()))) if p=='all' else totals[p]
            n=len(set.union(*ids.values())) if p=='all' else len(ids[p])
            out.append(dict(source=name,phase=p,runs=n,**dict(zip(columns,values))))
    r.table('environment',out)


def software():
    # Direct observables are exit status and event identity. Write/check roles are inherited proxies.
    rows=[]
    terminals=[]
    for idx,log in enumerate(r.compressed(BASE/'software.jsonl.gz')):
        if len(log['events'])<20:
            continue
        estimate=None
        submitted=False
        history=[]
        total=len(log['events'])
        for i,(w,c,rc,key) in enumerate(log['events'],1):
            invalidated=int(bool(w and estimate is True))
            if w:
                submitted=True
                estimate=None
            if c and submitted:
                estimate=None if rc is None else rc==0
            history=(history+[(key,rc)])[-8:]
            rows.append(dict(run=idx,phase=r.phase(i,total),write=w,check=c,no_rc=int(rc is None),
                invalidated=invalidated,check_positive=int(estimate is True),
                check_unknown=int(estimate is None),return_nonzero=int(rc is not None and rc!=0),
                repeated=int(m.period(history)>0)))
        # Join terminal reference only after the entire live loop.
        terminals.append(dict(run=idx,proxy='unknown' if estimate is None else 'ok' if estimate else 'failed',
                              terminal=int(log['passed']),finish=log['finish']))
    out=[]
    for tag,rs in [({'phase':'all'},rows)]+list(r.groups(rows,'phase')):
        out.append(dict(**tag,n=len(rs),runs=len({x['run'] for x in rs}),
           **{k:sum(x[k] for x in rs) for k in rows[0] if k not in ('run','phase')}))
    r.table('software',out)
    r.table('terminal',[dict(**key,runs=len(rs),passed=sum(x['terminal'] for x in rs),
                        failed=sum(1-x['terminal'] for x in rs)) for key,rs in r.groups(terminals,'proxy')])


def inherited():
    # Counter check only. No new M3 analysis, adjustments, models or probes.
    base=r.REPO/'state_relevance/results'
    src=next(x for x in r.read(base/'positive.csv') if x['subset']=='all' and x['policy']=='fresh_link')
    assert (src['issued'],src['hit'])==('803','744')
    assert len(list(r.read(base/'predictions.csv')))==2206
    rows=list(r.read(r.REPO/'state_metrics/v1/候选指标池.csv'))
    assert len(set(x['编号'] for x in rows))==45


def run():
    inherited()
    software()
    tales()


if __name__=='__main__':
    run()
