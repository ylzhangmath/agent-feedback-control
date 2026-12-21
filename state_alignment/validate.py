"""Offline checks. Neither weights nor network required."""
from cases import *
from monitor import inspect_product
from collections import Counter
def verify():
    for t in tasks('mechanism'):
        for j in range(8):
            for b in (0,1):
                for bug in (0,1):
                    value=artifact(t,j,b,bug)
                    for ref in (0,1):
                        y=(not bug and ref==b)
                        assert test_artifact(t,j,ref,value)==y==inspect_product(t,j,ref,value)
    for stem in ('','quadrant_'):
        cards=list(loadlines(DATA/('quadrants.jsonl' if stem else 'cases.jsonl')))
        assert len(cards)==(192 if stem else 1152)
        for a,r in zip(cards,loadlines(DATA/(stem+'scores.jsonl')),strict=True):
            assert a['id']==r['id'] and a['truth']==r['observed']==r['truth']
            t=a['task']
            assert a==(grid(t,*map(int,a['truth'][:2])) if stem else instance(t,a['case'],a['pos']))
    questions_saved=list(loadlines(DATA/'questions.jsonl'))
    assert questions_saved==list(questions(loadlines(DATA/'cases.jsonl')))
    assert Counter((e['kind'],e['key']) for e in questions_saved)==Counter((e['kind'],e['key']) for e in loadlines(DATA/'judged.jsonl'))
    assert all(int(r['correct'])==1 for r in csv.DictReader(open(OUT/'counterfactual.csv')))
    projects={t['key']:t for t in tasks('live')};n=win=tokens=0;gp=Counter()
    for a in loadlines(DATA/'agent.jsonl'):
        t=projects.pop(a['key']);s=new_session(t)
        assert a['limit']==s['limit']
        for i,e in enumerate(a['events']):
            assert not finished(s)
            prep_session(s)
            assert sha(prompt(s))==e['prompt_hash']
            idx=choose(e['logits'],t,i)
            assert idx==e['choice'] and len(e['logits'])==5 and e['tokens']>0
            r=advance(s,options(s)[idx])
            assert r=={k:v for k,v in e.items() if k not in ('choice','logits','tokens','prompt_hash')}
            good={k for k,v in enumerate(s['done']) if inspect_product(t,k,s['goal'][k],v)}
            assert sorted(good)==e['passed']
            n+=1;tokens+=e['tokens'];gp[e['align'],e['conform']]+=1
        assert s['done']==a['end'] and finished(s)
        win+=len(good)==8
    assert not projects and n==json.loads((DATA/'agent_meta.json').read_text())['decisions']
    print('replay ok',n,'tokens',tokens,'success',win,sorted(gp.items()))
if __name__=='__main__':verify()
