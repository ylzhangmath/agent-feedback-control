"""Post-protocol audits of the role of free information and persistence of a repaired clause."""
from control import *
def ceilings():
    rows=[];summary=defaultdict(Counter)
    for t,k,o,ps,full in cases():
        p=Problem(o);K=p.K;s=K.root;api=Archive(K,ps,full)
        safe=Tree(p);exact=Tree(p,0)
        # Full DOR is an informational counterfactual, never sold as a query in the policy search.
        parts={'DOR':K.y,'G':[st.goal for st in p.states],'L':[st.plan for st in p.states],
               'W':[play(o,v).product for v in K.values],
               'local':[(st.product[p.j] if p.op=='write' else tuple(sorted(b for j,b in st.cert if j==p.j))) for st in p.states]}
        for name,keys in [('none',()),('DOR',('DOR',)),('G',('G',)),('G+DOR',('G','DOR')),
                          ('GL',('G','L')),('GLW',('G','L','W')),('GLJ',('G','L','local'))]:
            masks=subset_mask(tuple(parts[x][i] for x in keys) for i in range(K.n))
            actual=next(m for m in masks.values() if m>>api.idx&1)
            a=int(bool(safe.stop(actual)));e=int(bool(exact.stop(actual)))
            va=int(all(safe.stop(m) for m in masks.values()))
            ve=int(all(exact.stop(m) for m in masks.values()))
            if name=='GLJ':assert ve==1
            if 'G' in keys:assert va==1
            row=dict(safe=a,exact=e,guaranteed_safe=va,guaranteed_exact=ve,
                 diagnosed=int(not K.ambiguous(actual)),safe_given_known=int(not K.ambiguous(actual) and a))
            rows.append(dict(key=t['key'],k=k,extra=name,**row))
            summary[name].update(row)
        # At the initial mixed input, any one joint defect pattern at the componentwise maximum
        # makes the cheapest shared action minimax optimal against positive query prices.
        if safe.stop(s):
            assert safe.stop(s)[0]==max(p.fee(a) for a in p.best)
    write(OUT/'extra_paths.csv',rows)
    write(OUT/'extra.csv',[dict(extra=name,**d) for name,d in summary.items()])
def persistence():
    key=lambda r:(r['key'],int(r['k']))
    src={(key(r),r['arm'],int(r['h'])):r for r in table('followup')}
    methods={key(r):r['arm'] for r in table('policies') if r['method']=='safe'}
    branches={(key(v),v['arm']):v['generated'] for v in loadlines(DATA/'branches.jsonl')}
    es={t['key']:e for t,e in logs()}
    rows=[]
    for (idx,arm,h),base in src.items():
        if arm!='keep' or h!=0:continue
        t,k=idx;choice=methods[idx]
        op,j,b=es[t][k-1]['action'];other=src[idx,choice,0]
        if other['passed']==base['passed']:continue
        assert op=='write' and int(other['passed'])==int(base['passed'])+1
        def adv(h):
            y=src[idx,choice,h];x=src[idx,'keep',h]
            assert x['goal']==y['goal']
            return int(y['board'][j]==y['goal'][j])-int(x['board'][j]==x['goal'][j])
        track=[adv(i) for i in range(7)]
        assert track[0]==1
        cause='persists';h0=7
        for h in range(1,7):
            if track[h]==1:continue
            h0=h
            a=src[idx,choice,h-1];x=src[idx,'keep',h-1]
            goal=src[idx,choice,h]['goal'][j]
            # First substep where relative advantage ceases in this round: edit, peer, then A.
            e=es[t][k+h-1]
            if a['board'][j]!=goal:cause='target_changed'
            elif e['peer'] and e['peer'][:2]==['write',j]:cause='peer_write'
            else:
                assert x['board'][j]!=goal
                y=branches[idx,choice][h-1][2];z=branches[idx,'keep'][h-1][2]
                assert y[:2]==['write',j] or z[:2]==['write',j]
                left=src[idx,choice,h]['board'][j]==goal;right=src[idx,'keep',h]['board'][j]==goal
                cause='base_caught_up' if left and right else ('reversal' if right else 'treated_lost')
            break
        rows.append(dict(key=t,k=k,j=j,arm=choice,first_loss=h0,cause=cause,**{'h'+str(i):v for i,v in enumerate(track)}))
    write(OUT/'persistence.csv',rows)
    print('initial benefit',len(rows),'first loss',Counter(x['cause'] for x in rows))
    print('persist to 6',Counter(x['first_loss'] for x in rows),'end',Counter(x['h6'] for x in rows))
if __name__=='__main__':persistence();ceilings()
