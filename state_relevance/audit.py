"""Unblind the committed reader records against the R16 expert labels."""
from collections import Counter
import numpy as np
import common as c
from readers import CODES
import assess


def codes(alias):
    with (c.DATA/(alias+'.jsonl')).open() as f:
        records=list(map(c.json.loads,f))
    assert len(records)==240
    result={}
    for k,rs in c.groups(records,'id'):
        assert sorted(r['order'] for r in rs)==list(range(4))
        v=np.array([np.roll(r['scores'],r['order']) for r in sorted(rs,key=lambda r:r['order'])])
        sequence=''.join(CODES[i] for i in v.argmax(1))
        result[k]=(sequence,CODES[v.mean(0).argmax()],sequence[0] if len(set(sequence))==1 else 'U')
    return result


def agreement(rows,a,b):
    same=sum(r[a]==r[b] for r in rows)
    pa,pb=(Counter(r[k] for r in rows) for k in [a,b])
    expected=sum(pa[k]*pb[k] for k in CODES)/len(rows)**2
    intersection=[r for r in rows if r[a]!='U' and r[b]!='U']
    return dict(left=a,right=b,same=same,n=len(rows),agreement=c.frac(same,len(rows)),
                kappa=c.frac(same/len(rows)-expected,1-expected),both=len(intersection),
                same_both=sum(r[a]==r[b] for r in intersection))


def join(predictions):
    def verdicts(name):
        with (c.DATA/(name+'.tsv')).open() as f:
            return {r['id']:r['decision'] for r in c.csv.DictReader(f,delimiter='\t')}
    first,extra=verdicts('audit'),verdicts('recheck')
    assert set(extra)=={k for k,v in first.items() if v=='U'}=={r['id'] for r in c.read('probes')}
    seen={(r['rid'],r['pos']):r for r in predictions}
    models={m:codes(m) for m in ('qwen','smol')}
    rows=[]
    for item in c.read('draw'):
        k=item['id']
        r=seen[item['rid'],item['pos']]
        assert r['domain']==item['domain'] and r['fresh']==item['fresh']
        row=dict(id=k,domain=r['domain'],rid=r['rid'],pos=r['pos'],long=item['long'],fresh=r['fresh'],
                 expert=r['expert'],blind=first[k],extra=extra.get(k,first[k]),gate=r['gate'])
        for name,model in models.items():
            sequence,avg,stable=model[k]
            row.update({name+'_order':sequence,name:avg,name+'_stable':stable})
        row['consensus']=row['qwen'] if row['qwen']==row['smol'] else 'U'
        rows.append(row)
    assert len(rows)==len({r['rid'] for r in rows})==60
    c.table('audit',rows)
    c.table('agreement',[agreement(rows,a,b) for a,b in [
       ('qwen','smol'),('qwen','blind'),('smol','blind'),('blind','extra'),
       ('qwen','expert'),('smol','expert'),('blind','expert'),('extra','expert')]])
    stats=[]
    for sub,rs in [('all',rows),('rechecked',[r for r in rows if r['id'] in extra])]+c.groups(rows,'domain'):
        for who in ['blind','extra','qwen','smol','qwen_stable','smol_stable','consensus','gate']:
            matrix=assess.cmatrix([r['expert'] for r in rs],[r[who] for r in rs])
            stats.append(dict(subset=sub,reader=who,
                invariant=sum(len(set(r[who+'_order']))==1 for r in rs) if who in models else '',
                **assess.stats(matrix)))
    c.table('readers',stats)
    return rows


if __name__=='__main__':
    join(assess.combine()[0])
