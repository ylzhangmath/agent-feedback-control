"""Prefix-only measurement. No observed outcomes or rollout metadata enter the readout."""
from roots25 import *
from fork24 import observer
from controller import CUTOFF
from math import log
from collections import Counter
GROUPS={
 'simple':'progress left cap',
 'room':'need slack inv_need last_item no_spare low_spare',
 'actor':'reopen error_write inspect wait_possible new_ids loses_ids correct_p proposed_p entropy',
 'history':'gap peak period writes10 inspect10 repeats10 gain10 loss10',
 'risk':'risk'
}
BLOCK={k:v.split() for k,v in GROUPS.items()}
MAIN=['simple','room','actor','history','risk']
MODELS={
 'simple':MAIN[:1],'room':MAIN[:2],'actor':MAIN[:3],'history':MAIN[:4],
 'risk':['simple','risk'],'full':MAIN
}
MODELS.update({'no_'+k:[v for v in MAIN if v!=k] for k in MAIN[1:]})
MODELS['no_logits']=MAIN


def columns(model):
    names=[v for k in MODELS[model] for v in BLOCK[k]]
    if model=='no_logits':
        names=[x for x in names if x not in ('proposed_p','entropy','correct_p')]
    return names


def folds():
    groups=defaultdict(list)
    for w in ar.jobs():
        groups[w.kind,w.limit].append(w.key)
    return {key:i%6 for xs in groups.values() for i,key in enumerate(sorted(xs,key=lambda v:a.sha(['R25',v])))}


def prefix(w,mon,z,slack,q,row,tail):
    actions=options(w.prompt())
    fix=proposal(w.prompt())[0]
    i=row[3]
    assert i!=fix and fix is not None and row[0]==a.sha(w.prompt())
    op,what=actions[i].split()
    new=actions[fix].split()[1].split('=')[0]
    ok={i for i,v in enumerate(mon.state['x']) if v==1}
    n=len(mon.state['g'])-len(ok)
    units=mon.state['req']
    def count(v):
        return sum(set(req)<=v for req in units)
    before=count(ok)
    assert before==len(z['M1']) and n==w.limit-w.t-slack
    after=count(ok|{mon.names[new]})
    loss=before-count(ok-{mon.names[what]}) if op=='reopen' else 0
    p=a.distribution(row[2])
    return dict(progress=before/len(units),left=w.limit-w.t,cap=w.limit,
          need=n,slack=slack,inv_need=1/n,last_item=int(n==1),no_spare=int(slack==0),low_spare=int(slack<=3),
          reopen=int(op=='reopen'),error_write=int(op in ('post','bind','book')),inspect=int(op=='consult'),
          wait_possible=int(slack>=1+int(op=='reopen') and w.limit-w.t>1),new_ids=after-before,
          loses_ids=loss,correct_p=p[fix],proposed_p=p[i],entropy=-sum(v*log(v) for v in p if v),
          gap=z['D05'][0],peak=z['D02'],period=z['D06'],writes10=sum(v[0] for v in tail),
          inspect10=sum(v[1] for v in tail),repeats10=sum(v[2] for v in tail),gain10=sum(v[3] for v in tail),
          loss10=sum(v[4] for v in tail),risk=q)


def features():
    assignments=folds()
    trunk={v['key']:v['events'] for v in ar.lines('trunk')}
    result=[]
    for w in ar.jobs():
        mon=observer(w)
        seen=set()
        tail=[]
        es=trunk[w.key]
        for row in es:
            if w.t:
                s,q,z=mon.read(*es[w.t-1][5:7])
                past=mon.cache['past'][-1]
                tail=(tail+[[past[4],past[5],past[6],past[0],past[1]]])[-10:]
                card=w.prompt()
                choices=options(card)
                fix=proposal(card)[0]
                if s>=0 and fix is not None and row[3]!=fix:
                    labels=dict(now=s<=3 or q>=CUTOFF,rule=s<=3,last=s==0)
                    selected={k:int(v and k not in seen) for k,v in labels.items()}
                    if any(selected.values()):
                        x=prefix(w,mon,z,s,q,row,tail)
                        assert set(x)==set(columns('full'))
                        result.append(dict(root=name(w),task=w.key,kind=w.kind,t=w.t,fold=assignments[w.key],
                                    **selected,original=choices[row[3]],candidate=choices[fix],units=mon.n,
                                    passed=len(z['M1']),**x))
                        seen.update(k for k,v in selected.items() if v)
            ar.restore(w,row)
    base=roots()
    assert len(result)==len(base)
    for z in result:
        assert {k for k in ('now','rule','last') if z[k]}==set(base[z['root']][3])
    return result


if __name__=='__main__':
    xs=features()
    print('cuts',len(xs),'fold support',Counter(z['fold'] for z in xs if z['now']))
