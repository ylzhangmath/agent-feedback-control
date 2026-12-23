"""Replay A and B. Observed marks and knowledge certificates versus archived process tags."""
from collections import Counter
import sys
import shared as io

M = io.REPO / 'state_measurement'
sys.path.insert(0, str(M))
from frames import projects, initial, advance
sys.path.pop(0)


def steps():
    old = {(r['run'],r['step']):r['M3ref'] for r in io.read('trace', M/'results')}
    for part,domain,task,rid,cap,setup,stream,refs in projects():
        s = initial(setup)
        for i,(ev,(actual,variants)) in enumerate(zip(stream,refs,strict=True),1):
            (_,_,mid,end),tag = variants[actual]
            assert old.pop((rid,i)) == tag
            op,j,v = ev['action']
            after = advance(s,ev)
            if op=='prepare':
                assert v==after['g'][j]
            before = s['x'].copy()
            if ev['peer']:
                before[ev['peer'][1]] = ev['peer'][2]
            # A new valid component may itself be an unaccepted prerequisite.
            write = op in ('write','set')
            valid = write and v == after['g'][j]
            component = valid and before[j]!=v and any(j in path for path in setup['needs'])
            guard = op=='reopen' or (write and not valid)
            yield dict(part=part,domain=domain,rid=rid,step=i,op=op,tag=tag,
                       gain=int(bool(end-mid)),loss=int(bool(mid-end)),
                       K=int(s['seen'] != after['seen']),conflict=int(guard),
                       component=int(component))
            s=after
    assert not old


def audit():
    rows=list(steps())
    assert len(rows)==9095
    io.table('workspace_steps',rows)
    counts,miss=[],[]
    for name,rs in [('all',rows)]+io.groups(rows,'part')+io.groups(rows,'domain'):
        for key in sorted({(r['gain'],r['loss'],r['K']) for r in rs}):
            here=[r for r in rs if (r['gain'],r['loss'],r['K'])==key]
            labels=Counter(r['tag'] for r in here)
            counts.append(dict(subset=name,plus=key[0],minus=key[1],K=key[2],n=len(here),
                **{k:labels[k] for k in ('gain','prep','harm','none')},
                prerequisite=sum(r['component'] for r in here),conflict=sum(r['conflict'] for r in here)))
        for mode in ['Y','K','YK','YK_component']:
            # This common conflict guard is available only in the controlled environment.
            def rule(r):
                if 'Y' in mode and r['gain']:
                    return 'gain'
                if r['conflict'] or ('Y' in mode and r['loss']):
                    return 'harm'
                if ('K' in mode and r['K']) or ('component' in mode and r['component']):
                    return 'prep'
                return 'none'
            wrong=Counter(r['tag'] for r in rs if rule(r)!=r['tag'])
            miss.append(dict(subset=name,rule=mode,n=len(rs),miss=sum(wrong.values()),
                         **{k:wrong[k] for k in ('gain','prep','harm','none')}))
    io.table('workspace_profiles',counts)
    io.table('workspace_misses',miss)


if __name__=='__main__':
    audit()
