"""Cross-check cutoffs, target orientation and held-out provenance without fitting."""
import json
from collections import Counter
from live import DATA, REPO, read, PROMPT, r, m
from streams import controlled, replay, local_outcomes, public_iter, locals_iter
from design import encode,history_row


def audit():
    info=json.loads((DATA/'policy.json').read_text())
    assert info['prompts']==PROMPT
    assert all(info[k]==json.loads((REPO/'state_trajectory/worker.json').read_text())[k]
               for k in ['weight_sha256','tokenizer_sha256','model','revision'])
    nt=ni=total=0
    for p in 'ABC':
        count=0
        for rec in read(p):
            for z in rec['events']:
                nt+=z[1] if p=='A' else z['tokens']
                ni+=1
        for run in replay(p):
            count+=1
            n=len(run[5])
            zs,gold=controlled(run)
            if p=='C':
                partial,_=controlled(run,True)
            for j,z in enumerate(zs[:-1]):
                if j+1==len(zs)//2:
                    cut=(*run[:7],run[7][:j+1],(run[-1][0],run[-1][1][:j+1]) if p=='C' else None)
                    assert controlled(cut)==(zs[:j+1],gold[:j+1])
                    if p=='C':
                        assert controlled(cut,True)[0]==partial[:j+1]
                if len(z['M1'])==n:
                    continue
                total+=1
                labels=local_outcomes(gold,j,n,p)
                future=zs[j+1:j+11]
                before=set(z['M1'])
                endpoint=set(future[-1]['M1'])
                assert labels['P10']==(before<=endpoint and len(endpoint)>len(before))
                if before:
                    assert labels['R10']==int(not before<=endpoint)
                    assert labels['any_loss']==any(not before<=set(v['M1']) for v in future)
                else:
                    assert labels['R10']==labels['any_loss']==-1
                assert labels['T']==int(len(zs[-1]['M1'])==n)
                assert labels['P10']+max(0,labels['R10'])<=1
                assert labels['ever']>=labels['T']
        assert count==(24 if p=='A' else 32)
    print('New tasks 88, decisions',ni,'input tokens',nt,'incomplete live cuts',total)


def check_encoded(items):
    # Rebuild from a truncated prefix independently at every 17th check.
    cache=[]
    last=None
    n=0
    for idx,(h,y,z,i,u) in enumerate(items):
        if h['rid']!=last:
            cache=[]
            j=0
            last=h['rid']
        cache=(cache+[history_row(v) for v in z[j:i]])[-10:]
        if idx%17==0:
            n+=1
            truncated=z[:i+1]
            assert encode(h,z[i],u,cache)==encode(h,truncated[-1],u,[history_row(t) for t in truncated[:-1]])
        j=i
    return n


if __name__=='__main__':
    audit()
    for part in ('O','X','S'):
        print(part,'prefix checks',check_encoded(public_iter(part)))
