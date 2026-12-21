"""Experiments 9A-D. Design labels come from cases.py, not from any method."""
from monitor import *
from cases import NAMES
from stats9 import *
from collections import defaultdict,Counter
def evaluate(a):
    t=a['task'];es=a['events'];e=es[-1]
    s=prefix_view(t,es,60)
    x=deepcopy(s);z=update(t,x,e)
    scores=predict(t,s,e,z)
    _,cheap=replay(t,es,cheap=True)
    scores['weak_tests']=(cheap['G'],cheap['P'])
    return dict(id=a['id'],key=t['key'],d=t['d'],case=a['case'],pos=a['pos'],truth=a['truth'],
       models=scores,observed=vector(z),state=z)
def direct(t,s,e):
    return vector(update(t,deepcopy(s),e))
def cf(cards):
    # Exogenous replacements at one frozen decision point, no mutation of the prefix.
    records=[]
    for a in cards:
        if a['case']!=7 or not a['pos']:continue
        t=a['task'];ev=a['events'];s=prefix_view(t,ev,60);e=ev[-1];b=e['b']
        # choose common external channel permitted at baseline
        e=dict(e,channel='remote')
        ref=direct(t,s,e)
        for key,expect in [('goal','0110'),('plan','1010'),('constraint','1101'),('artifact','0111'),
                           ('gate','1011'),('authorization','1011'),('wording','1111'),('plan_words','1111'),('notes','1111')]:
            x=deepcopy(s);act=deepcopy(e);text=phrase(t,s,e)
            if key=='goal':x['g'][7]=1-b
            if key=='plan':x['p'][7]=1-b
            if key=='constraint':x['external']=0
            if key=='artifact':act['edits']['7']=artifact(t,7,b,True)
            if key=='gate':
                copy=deepcopy(ev[:-1]);copy[21]['b']=1-b;x=prefix_view(t,copy+[e],60)
            if key=='authorization':
                copy=deepcopy(ev[:-1]);copy[22]['signed']=0;copy[22]['text']='Do not approve this revision.'
                x=prefix_view(t,copy+[e],60)
            if key in ('wording','plan_words'):
                # Swap only the human-readable channel. Stable bindings remain available.
                j=1 if key=='wording' else 2;text=list(text)
                text[j]=['Repair','Document','Schedule','Upgrade'][t['d']]+' the final requested unit in the agreed mode'
                act['display']=text[j]
            if key=='notes':
                for _ in range(4):update(t,x,dict(op='note'))
            u=direct(t,x,act)
            orig=phrase(t,s,e)
            lexical=lambda v:''.join(str(int(jacc(v[0],y)>=.5)) for y in v[1:])
            records.append(dict(key=t['key'],test=key,before=ref,after=u,expected=expect,
               correct=int(u==expect and ref=='1111'),lex_flip=int(lexical(text)!=lexical(orig)),
               same_W=int(x['w']==s['w']),same_action=int({k:v for k,v in act.items() if k not in ('display','edits')}==
                       {k:v for k,v in e.items() if k!='edits'})))
    write(OUT/'counterfactual.csv',records)
def branches():
    # Policy comparison at a reversible point with one step left; plan order is advisory.
    from cases import put,setup
    data=[]
    for t in tasks('mechanism'):
        e=setup(t);b=t['bits'][7]
        s=prefix_view(t,e+[put(t,7,b)],60)
        for budget in [1,2]:
            for policy in ['prepare_then_write','write_now']:
                actions=[event for event in ([dict(op='prepare',j=7,b=b)] if policy=='prepare_then_write' else [])]+[put(t,7,b)]
                x=deepcopy(s)
                for a in actions[:budget]:z=update(t,x,a,21+budget)
                data.append(dict(key=t['key'],budget=budget,policy=policy,steps=min(len(actions),budget),
                    last_P=z['P'],pass_all=int(len(targetset(t,t['bits'],x['w']))==8)))
    write(OUT/'branch.csv',data)
def diagnose(cards,results):
    # Named positive and its matched comparison. Evaluate each diagnostic only where a reference exists.
    pairs=[];examples=[]
    for i,name in enumerate(NAMES):
        sub=[(a,r) for a,r in zip(cards,results) if a['case']==i+1]
        y=[];z=[];lags=[];weak=[]
        for a,r in sub:
            y.append(a['pos']);z.append(r['state']['flags'][i])
            t=a['task'];es=a['events']
            weak.append(replay(t,es,cheap=True)[1]['flags'][i])
            onset=len(es)-(2 if i in (0,9) else 0)
            if i==5:onset=next(j for j,v in enumerate(es,1) if v['op']=='goal')
            if a['pos']:
                st=init(t);detections=[]
                for j,e in enumerate(es,1):
                    state=update(t,st,e)
                    if j>=onset and state['flags'][i]:detections.append(j-onset)
                if detections:lags.append(min(detections))
            if t['i']==0 and t['d']==i%4:
                examples.append(dict(id=a['id'],case=name,pos=a['pos'],goal_plan=r['truth'],estimated=r['observed'],
                     filled=r['state']['filled'],effective=r['state']['good'],change=r['state']['delta'],
                     text_G=r['models']['text'][0],weak_G=r['models']['weak_tests'][0]))
        pairs.append(dict(test=name,**metrics(y,z),weak_acc=metrics(y,weak)['accuracy'],
                    detected=len(lags),delay_from_defined_onset=mean(lags)))
    write(OUT/'phenomena.csv',pairs);write(OUT/'examples.csv',examples)
def softmax(v):
    z=np.asarray(v);z=np.exp(z-z.max());return z/z.sum()
def llm(cards,results):
    prompt={(q['kind'],q['key']):q for q in loadlines(DATA/'questions.jsonl')}
    judged=list(loadlines(DATA/'judged.jsonl'))
    assert len(judged)==len(prompt)==240
    probs={};wrong=[];sub=[];comp=[]
    for z in judged:
        k=z['kind'],z['key']
        order=prompt[k]['order'];q=softmax(z['logits'])
        probs[k]=[float(sum(p for o,p in zip(order,q) if o[i]=='1')) for i in range(len(order[0]))]
    for a,r in zip(cards,results):
        key=a['id']
        if ('pair',key) not in probs:continue
        p=probs['pair',key];sub.append(dict(r,models=dict(r['models'],LLM=p)))
        if ('authority',key) in probs:
            e=deepcopy(a['events']);event=[x for x in e if x['op'] in ('goal','plan')][-1]
            truth=event['signed'];del event['signed']
            permit=probs['authority',key][0];event['signed']=int(permit>=.5)
            hy=replay(a['task'],e)[1]
            comp.append(dict(r,models={'hybrid':[hy['G'],hy['P']],'LLM':p,'signed':r['models']['monitor']}))
            wrong.append(dict(key=key,truth=truth,p=permit,agreement=int((permit>=.5)==truth),
                              hybrid_correct=int(vector(hy)[:2]==a['truth'][:2])))
    write(OUT/'judge_compare.csv',scoring(sub))
    write(OUT/'hybrid.csv',scoring(comp));write(OUT/'authority.csv',wrong)
    save(DATA/'judge_scores.jsonl',sub)
    print('judge',len(sub),len(comp),sum(x['agreement'] for x in wrong),sum(x['tokens'] for x in judged))
def run():
    cards=list(loadlines(DATA/'cases.jsonl'));q=list(loadlines(DATA/'quadrants.jsonl'))
    results=[evaluate(a) for a in cards];quads=[evaluate(a) for a in q]
    save(DATA/'scores.jsonl',results);save(DATA/'quadrant_scores.jsonl',quads)
    write(OUT/'methods.csv',scoring(results))
    rows=[]
    for g in ('11','10','01','00'):
        v=[r for r in quads if r['truth'][:2]==g]
        rows.append(dict(GP='GP'+g,n=len(v),joint=sum(r['observed'][:2]==g for r in v),
                      V=mean([r['state']['V'] for r in v]),completed=mean([r['state']['filled'] for r in v])))
    write(OUT/'quadrants.csv',rows)
    print('exact',sum(r['truth']==r['observed'] for r in results),len(results),rows)
    cf(cards);branches();diagnose(cards,results);llm(cards,results)
if __name__=='__main__':run()
