"""Matched component edits, masked plan receipts and adversarial withdrawal chains."""
from monitor11 import *
from itertools import product
from collections import Counter
import gzip
def event(edit=None,peer=None,offers=None,winner=-1,action=None):
    return dict(edit=edit,peer=peer,offers=offers or [],winner=winner,action=action)
def settings():
    for m,partial,n in product((2,4),(0,1),(1,2)):
        for seen,own,peer,invalid,fast,win in product(([1] if m==2 else [0,1]),[-1,0,1],
             ([-1] if n==1 else [-1,0,1]),[0,1],[0,1],range(-1,n)):
            yield m,partial,n,seen,own,peer,invalid,fast,win
def make(t,v):
    m,partial,n,seen,own,peer,invalid,fast,win=v
    j=rng('r11-focal',t['key']).randrange(8);h=j^1
    a=t['bits'][j];b=(a+1)%4;d=t['bits'][h];f=(d+1)%4
    x=b if seen else (a+2)%4
    z=b if m==2 else (a+3)%4
    # Cancelling 3 on j exposes 2 while h may stay at 3. Only the cancellation scope changes.
    es=[event(['set',1,[[j,x]],1]),event(['set',2,[[j,a]],1]),
        event(['set',3,[[j,z],[h,f]],1]),event(['undo',3,[j] if partial else [j,h],1])]
    es.append(event(action=None if own<0 else ['write',j,[a,b][own]]))
    es.append(event(['undo',1,[j],1]))
    goal=t['bits'][:];goal[h]=f if int(t['key'][-2:])%2 else d
    old=goal[:];old[j]=b if invalid else a
    es.append(event(offers=[[old,0]],winner=0))
    # Both planners can make the same recommendation. Skipping the receipt makes attribution ambiguous.
    cand=goal[:]
    es.append(event(peer=None if peer<0 else ['write',j,[a,b][peer]],
             offers=[[cand,fast] for _ in range(n)],winner=win,action=['write',j,b]))
    return es
def aggregate(group):
    ct=defaultdict(list)
    for x,y in group:ct[x].append(y)
    err=mix=0
    for answers in ct.values():
        counts=Counter(answers);err+=len(answers)-max(counts.values())
        if len(counts)>1:mix+=len(answers)
    return err,mix
def run():
    tab=table();tot=defaultdict(Counter);examples={}
    fields=['key','m','partial','n','seen','own','peer','invalid','fast','win','D0','team','D','prior','owner_only',
        'local','broad','O','R','credit0','guess0','coarse_error','short_error']
    with (DATA/'pairs.csv.gz').open('wb') as f,gzip.GzipFile(fileobj=f,mode='wb',mtime=0,filename='') as out:
        out.write((','.join(fields)+'\n').encode())
        for t in topics():
            buckets=defaultdict(list)
            for serial,v in enumerate(settings()):
                es=make(t,v);m=Monitor(t,tab)
                for k,e in enumerate(es[:-1],1):
                    m.change(e['edit']);m.act(e['peer'],1);m.plan(e,k);m.act(e['action'],0)
                peer,p,a=check_step(m,es[-1],es)
                j=a['unit'];key=tuple(v[:3]);c=tot[key];c['n_rows']+=1
                for name in ('D0','team','D','prior','owner_only','local','broad'):
                    c[name]+=a[name]
                    c[name+'_fp']+=int(a[name]>a['D']);c[name+'_fn']+=int(a[name]<a['D'])
                c['ambig_D']+=a['uncertain']
                c['O']+=p['O'];c['R']+=p['R']
                c['same_content_fp']+=int(p['inferred'][0]>p['accepted'][0])
                for i,label in enumerate(('keep1','keep2','whole')):
                    c[label+'_g']+=int(bool(p['errors'][i]))
                    for q in (0,1):c[label+'_'+'OR'[q]]+=int(p['others'][i][q]!=p['OR'[q]])
                # Public base fixes current goal, W, proposal payload and old + effective plan.
                # It excludes superseded requirements, actor history and who won the plan update.
                base=(tuple(p['goal']),tuple(p['product']),dump(p['old']),dump(p['current']),dump(es[-1]['offers']),a['H'])
                for name,extra,answer in [('H',(),a['D']),('author',(a['last_owner'],),a['D']),
                   ('archive',(a['ever'],),a['D']),('both',(a['last_owner'],a['ever']),a['D']),
                   ('credit',(),p['accepted'][0]),('event',(),p['R'])]:
                    buckets[key,name].append(((base,extra),answer))
                row=[t['key'],*v,*[a[x] for x in fields[10:17]],p['O'],p['R'],p['accepted'][0],p['inferred'][0],*map(int,(bool(p['errors'][2]),bool(p['errors'][0])))]
                assert len(row)==len(fields)
                out.write((','.join(map(str,row))+'\n').encode())
                if a['D']!=a['D0']:examples.setdefault(('false_positive' if a['D0'] else 'false_negative'),(t,serial,es,p,a))
                if p['accepted']!=p['inferred']:examples.setdefault('attribution',(t,serial,es,p,a))
            for (key,name),group in buckets.items():
                err,mix=aggregate(group)
                tot[key][name+'_min']+=err;tot[key][name+'_mixed']+=mix
    write(OUT/'factorial.csv',[dict(modes=k[0],partial=k[1],writers=k[2],**c) for k,c in tot.items()])
    save(DATA/'examples.jsonl',(dict(cause=k,task=t,serial=i,events=es,plan=p,write=a) for k,(t,i,es,p,a) in examples.items()))
    print('Controlled endpoints',sum(x['n_rows'] for x in tot.values()))
def layers():
    # Equal final goal, equal ever-effective set, equal board and plan. Each buried bit can be queried by pops.
    rows=[];t=next(topics());t=dict(t,bits=[0]*8)
    for length in (1,2,4,6,8,10):
        histories=set();hidden=set();err=[0]*4
        for seq in product((0,1),repeat=length):
            # Initial fixed 1 guarantees both symbols occurred, regardless of the buried sequence.
            ls=[Ledger(t,cap=k) for k in (1,2,4,None)]
            es=[['set',1,[[0,1]],1]]
            es.extend(['set',i+2,[[0,b]],1] for i,b in enumerate(seq))
            es.append(['set',length+2,[[0,0],[1,1]],1])
            for e in es:goals=[l.ingest(e) for l in ls]
            assert goals[-1][:2]==[0,1]
            hidden.add(dump(ls[-1].layers))
            answers=[];bad=[False]*4
            for i,b in enumerate(reversed(seq)):
                e=['undo',length+2-i,[0],1];goals=[l.ingest(e) for l in ls]
                base=[0,1]+[0]*6
                assert goals[-1]==[b,1]+[0]*6
                answers.append(int(goals[-1]!=base))
                for j,g in enumerate(goals):bad[j]|=bool(g!=base)!=bool(b)
            histories.add(tuple(answers))
            err=[x+int(y) for x,y in zip(err,bad)]
        assert len(histories)==len(hidden)==2**length and err[-1]==0
        rows.append(dict(depth=length,distinct=len(histories),keep1_wrong=err[0],keep2_wrong=err[1],keep4_wrong=err[2],ledger_wrong=err[-1]))
    write(OUT/'layers.csv',rows)
def budget():
    # One last step; the single unresolved clause has or lacks a preparation token.
    rows=[]
    for t in topics():
        for ready in (0,1):
            g=t['bits'];w=g[:];w[0]=-1
            old=g[:];old[0]=(g[0]+1)%4
            p=[g,0]
            for left in (1,2):
                bad,r=plan_read(g,w,[old,0],p,t['permit'],{(0,g[0])} if ready else set(),[p],left)
                assert not bad and r[0]==int(ready or left==2)
                rows.append(dict(key=t['key'],ready=ready,left=left,O=bad,R=r[0]))
    write(OUT/'budget.csv',rows)
if __name__=='__main__':run();layers();budget()
