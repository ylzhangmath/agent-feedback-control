"""Checkpoint interface with reliable current references. The clock and before-product are public.
Pack one ternary code per unit. No full record of old targets, writes, or past plans.
"""
from matched import *
def drift(code,adopted,act,goal,w):
    # Issuer provides only the ID that actually changed at this step, not a version counter.
    if adopted is not None:
        k=3**adopted
        code+=(1-(code//k)%3)*k
    if act[0]!='write':return None,code
    _,j,b,_=act;k=3**j;trit=(code//k)%3
    D=int(trit==2 and w[j]==b and goal[j]!=b)
    if trit:code+=(2-trit)*k
    assert 0<=code<3**8
    return D,code
def boundary(goal,w,old,cert,q,candidate):
    # One ephemeral bit can cross the plan replacement boundary.
    if not candidate:return None
    def cost(lane):
        left=[i for i in range(8) if goal[i]!=w[i]]
        return len(left)+sum((i,goal[i]) not in cert for i in left if lane==0)
    return bool(old[0]!=goal or (old[1] and not q) or cost(old[1])>cost(candidate[1]))
def decode(goal,plan,cert,permit,w,left,proposal,change_worthwhile):
    O=int(plan[0]!=goal or plan[1]>permit)
    if not proposal:return O,None
    # Equality alone cannot prove approval. Strict improvement rules out an unchanged valid plan.
    need=sum(1+int(plan[1]==0 and (i,b) not in cert) for i,b in enumerate(goal) if w[i]!=b)
    R=int(not O and plan==proposal and change_worthwhile and need<=left)
    return O,R
def check(t,es,verify_all):
    state=fresh(t);code=0
    for k,e in enumerate(es,1):
        change=e['user'];unit=change[0] if change and change[2] else None
        # The generator never signs a redundant user request.
        if unit!=None:assert state[0][unit]!=change[1]
        z=update(state,e,t['permit'],k)
        d,code=drift(code,unit,e['action'],z['g'],z['w'])
        if not verify_all and k<len(es):continue
        a=e['offer'];proposal=(tuple(a[0]),a[1]) if a else None
        bit=boundary(z['g'],z['w'],z['l'],z['k'],z['q'],proposal)
        o,r=decode(z['g'],z['p'],z['k'],z['q'],z['w'],z['left'],proposal,bit)
        assert (d,o,r)==reference(t,es[:k])[0][2:]
    return symbols((d,o,r))
def extra():
    # Produce paired witnesses for each field of each pooled minimum.
    rows=list(__import__('csv').DictReader((OUT/'minimum.csv').open()))
    forms=[a['minimal'] for a in rows if a['query']=='DOR' and a['holdout']=='pooled']
    missing=[(f,k) for f in forms for k in f]
    out=[];bitcheck=Counter()
    for t in topics():
        for c in blocks(t):
            if not missing:break
            seen=defaultdict(dict)
            for serial,v in enumerate(variants()):
                u,es=build(t,c,v);z,y=classify(u,es)
                for f,k in missing[:]:
                    key=f,k;obs=tuple(z[a.lower()] for a in f if a!=k)
                    if obs not in seen[key]:seen[key][obs]=(serial,y,z[k.lower()])
                    a,b,value=seen[key][obs]
                    if b[2:]!=y[2:]:
                        out.append(dict(minimal=f,drop=k,key=t['key'],block=c['block'],first=a,second=serial,
                          before=dump(value),after=dump(z[k.lower()]),DOR1=symbols(b[2:]),DOR2=symbols(y[2:])))
                        missing.remove(key)
    assert not missing
    write(OUT/'removal.csv',out)
def run():
    by_key={t['key']:t for t in topics()};n=m=0
    for a in loadlines(DATA/'live.jsonl'):
        check(by_key[a['key']],a['events'],True);n+=len(a['events'])
    for row in loadlines(DATA/'matched.jsonl'):
        t=by_key[row['key']];c=list(blocks(t))[row['block']]
        for v,y in zip(variants(),row['truth'],strict=True):
            u,es=build(t,c,v)
            assert check(u,es,False)==y[2:];m+=1
    extra()
    print('Packed history and one comparison bit verified',n,m)
if __name__=='__main__':run()
