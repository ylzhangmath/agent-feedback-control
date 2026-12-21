"""Sensitivity after finding a lag/action confound. Move the clock within the SAME matched block."""
from matched import *
def signed_d(es,n,z):
    # In this generator EVERY signed user message is an effective change (no no-ops).
    # Its presence does not require recovering the value before the truncated suffix.
    _,j,b,_=es[-1]['action']
    if es[-1]['action'][0]!='write':return None
    changed=False;post=False
    for e in es[-n-1:]:
        u=e['user']
        if u and u[0]==j and u[2]:changed=True;post=False
        if e is not es[-1] and changed and e['action'][:2]==['write',j]:post=True
    return int(post and z['w'][j]==b and z['g'][j]!=b)
def run():
    aggregate=[];details=[]
    for t in topics():
        for c in blocks(t):
            r=rng('R10-paired-time',t['key'],c['block'])
            original=None
            for band,lag in zip(['short','middle','long'],[r.randint(2,5),r.randint(7,10),r.randint(14,16)]):
                tabs={k:{} for k in ('6','12','GPQK6','GPQK12')};codes=defaultdict(list);Y=[];seen=[];diff=defaultdict(list)
                alternative=defaultdict(list)
                for v in variants():
                    u,es=build(t,dict(c,lag=lag),v);z,y=classify(u,es)
                    # Same clock at verdict, action, artifact, sufficient inputs and truth for every variant.
                    seen.append((base(u,z),z['g'],z['p'],z['l'],z['h'],z['a'],z['k'],z['q'],y))
                    Y.append(y)
                    for mode in tabs:
                        codes[mode].append(intern(tabs[mode],observation(u,es,z,mode)))
                    for n in ('6','12'):
                        proxy=recent(u,es,int(n));proxy['w']=z['w']
                        diff[n].append(read(proxy))
                        diff['GPQK'+n].append(read(dict(z,l=proxy['l'],h=proxy['h'])))
                        alternative['GPQK'+n].append(signed_d(es,int(n),z))
                if original is not None:assert seen==original
                else:original=seen
                Y=np.array(Y,int)
                for code,values in codes.items():
                    mat=conflicts(np.array(values),Y)
                    p=np.array(diff[code],int);error=Y!=p
                    if code in alternative:
                        p[:,2]=alternative[code]
                    fixed=Y!=p
                    for j,axis in enumerate([*AXES,'J','DOR']):
                        err=error[:,j] if j<5 else error[:,(0 if j==5 else 2):].any(axis=1)
                        after=fixed[:,j] if j<5 else fixed[:,(0 if j==5 else 2):].any(axis=1)
                        assert min(sum(err),sum(after))>=mat[0,j]
                        details.append(dict(key=t['key'],d=t['d'],block=c['block'],band=band,lag=lag,view=NAMES[code],
                              query=axis,n=len(Y),forced=mat[0,j],ambiguous=mat[1,j],errors=int(sum(err)),after=int(sum(after))))
        if t['i']==15:print('retimed',t['key'],flush=True)
    sums=defaultdict(lambda:np.zeros(5,int))
    for a in details:
        sums[a['view'],a['band'],a['query']]+=np.array([a[k] for k in ['n','forced','ambiguous','errors','after']])
    for (name,band,q),(n,b,m,e,a) in sums.items():
        aggregate.append(dict(view=name,band=band,query=q,n=n,forced=b,ambiguous=m,errors=e,
                              floor=b/n,coverage=1-m/n,actual=e/n,signed_reset=a/n))
    write(OUT/'time_blocks.csv',details);write(OUT/'time_control.csv',aggregate)
if __name__=='__main__':run()
