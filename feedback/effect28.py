"""All legal single actions and their fallback on matched prefixes."""
from arena_fc import *

CUTS=(12,24,33)


def evaluate(world,k,arm,base):
    x=world.x
    legal=arm in x['menu']
    a0=arm if legal else 'C'
    w=copy.deepcopy(world)
    ev=w.commit(a0)
    while len(w.events)<w.cap:
        w.step_in()
        w.commit('C')
    end=w.events
    ok,quality=outcome(end)
    old_ok,old_quality=outcome(base)
    ref=x['passed']
    at=x['menu'].get(a0)
    target=at if at is not None and at>=0 else x['j']
    miss=target in x['bad']
    fixed=ev['x'][target]==x['g'][target]
    fee=(COST[a0]+CHECK+STATE) if arm!='C' else 0.
    changed=ev['ev']['action']!=x['proposed'] or a0=='P'
    loss=len(ref-set(end[-1]['ok']))
    current=len(ev['ok'])
    subsequent=len(end[k+2]['ok'])
    row=dict(task=w.key,k=k,domain=c.DOM[w.d],env=w.job['env'],arm=arm,legal=int(legal),actual=a0,
             target=target,miss=int(miss),repaired=int(miss and fixed),
             correct_write=int(ev['ev']['action']==['write',target,x['g'][target],0]),
             changed=int(changed),new_call=int(bool(ev['extra'])),cost=fee,progress=len(ref),
             before_bad=len(x['bad']),plan_invalid=1-x['fit'],danger=x['danger'],
             immediate=current-len(ref),impact=current-len(base[k-1]['ok']),plus3=subsequent-len(ref),
             effect3=subsequent-len(base[k+2]['ok']),keep=len(ref)-loss,lost=loss,
             lost_extra=loss-len(ref-set(base[-1]['ok'])),initial_loss=len(ref-set(ev['ok'])),
             new_error=int(ev['ev']['action'][0]=='write' and not fixed),
             passed=ok,quality=quality,before=old_ok,base_q=old_quality,
             diff_q=quality-old_quality,win=int(ok>old_ok),harm=int(ok<old_ok),
             gain=ok-old_ok-fee,net=ok-w.cap*TOOL-fee)
    return row,end[k-1:]


def aggregate(rows,arm,scope):
    fixed=sum(v['miss'] for v in rows)
    mean=lambda name:sum(v[name] for v in rows)/len(rows)
    return dict(arm=arm,scope=scope,points=len(rows),**paired(rows,'gain',28),
        **{name:mean(name) for name in ('legal','changed','new_call','cost','correct_write','immediate',
            'impact','plus3','effect3','initial_loss','lost','lost_extra','new_error','passed','quality','diff_q','net')},
        wins=sum(v['win'] for v in rows),harm=sum(v['harm'] for v in rows),miss=fixed,
        repaired=sum(v['repaired'] for v in rows)/fixed if fixed else '')


def main(out=ROOT/'r28'):
    out.mkdir(exist_ok=True)
    rows=[]
    logs=[]
    for job in jobs(28,32):
        w=World(job)
        roots={}
        for k in range(1,w.cap+1):
            w.step_in()
            if k in CUTS:
                roots[k]=copy.deepcopy(w)
            w.commit('C')
        logs.append(dict(task=w.key,route='base',events=w.events))
        for k,v in roots.items():
            for arm in ACTIONS:
                record,trace=evaluate(v,k,arm,w.events)
                rows.append(record)
                if record['actual']=='C':
                    assert trace==w.events[k-1:]
                else:
                    logs.append(dict(task=w.key,route=arm,k=k,events=trace))
    write(out,'points',rows)
    store(out,'branches',logs)
    table=[]
    common=[]
    for arm in ACTIONS:
        armset=[v for v in rows if v['arm']==arm]
        legal=[v for v in armset if v['legal']]
        table.append(aggregate(armset,arm,'all'))
        if legal:
            table.append(aggregate(legal,arm,'legal'))
        for key in ('domain','env','k','plan_invalid','danger'):
            for val in sorted({v[key] for v in legal}):
                table.append(aggregate([v for v in legal if v[key]==val],arm,key+'='+str(val)))
        for ref in ('L','T','D'):
            if arm==ref:continue
            baseline={(x['task'],x['k']):x for x in rows if x['arm']==ref and x['legal']}
            cohort=[dict(v,pair=v['gain']-baseline[v['task'],v['k']]['gain']) for v in legal
                    if (v['task'],v['k']) in baseline]
            if cohort:
                common.append(dict(a=arm,b=ref,points=len(cohort),**paired(cohort,'pair',28)))
    write(out,'matrix',table)
    write(out,'common',common)
    print('R28',len(logs),len(rows),len(common))


if __name__=='__main__':
    main()
