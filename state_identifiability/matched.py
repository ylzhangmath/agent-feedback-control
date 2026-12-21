"""Paired prefixes. Each block has a fixed task, W, action, clock and current proposal.
The controlled distribution deliberately oversamples switches, rejections and reversals.
"""
from diagnosis import *
from itertools import product
import numpy as np
FIELDS='GPQKLAH'
STAGES=['short','medium','long','mixed']
def blocks(t):
    r=rng('paired10',t['key']);j,h=r.sample(range(8),2)
    left=[1,2,4,8];r.shuffle(left)
    for i,stage in enumerate(STAGES):
        n=T+1-left[i];lo,hi=[(2,5),(7,10),(13,16),(2,16)][i]
        lag=r.randint(lo,min(n-9,hi))
        a=t['bits'][j]^(i%2);w=a^(i//2)
        cand=t['bits'][:];cand[j]=r.randrange(2);cand[h]=r.randrange(2)
        yield dict(key=t['key'],block=i,d=t['d'],j=j,h=h,act=a,w=w,lag=lag,step=n,
                   offer=cand,lane=r.randrange(2),extra=r.randrange(2))
def variants():
    # q=0 rejected, q=1 accepted once, q=2 accepted away and back.
    # write timing, other-unit change, previous plan mode/lane, approval, permit, preparation
    for q,post in [(0,0),(1,0),(1,1),(2,0),(2,1)]:
        for rest in product((0,1),repeat=6):yield (q,post,*rest)
def build(t,c,v):
    q,post,other,prior_mode,prior_lane,approved,permit,prepared=v
    t=dict(t,permit=permit);j,h=c['j'],c['h'];n=c['step'];pulse=n-c['lag'];b=t['bits'][j]
    old=t['bits'][:];old[j]=prior_mode
    es=[dict(action=['inspect',j,b,0],user=None,offer=None) for _ in range(n)]
    for e,i in zip(es,[i for i in range(8) if i not in (j,h)]):
        e['action']=['write',i,t['bits'][i],0]
    if c['extra']:es[6]['action']=['write',h,t['bits'][h],0]
    if q==2:es[6]['user']=[j,1-b,1]
    es[pulse-2]['offer']=[old,prior_lane,1]
    es[pulse-1]['user']=[j,b if q==2 else 1-b,int(q>0)]
    es[pulse if post else 7]['action']=['write',j,c['w'],0]
    es[pulse]['user']=[h,1-t['bits'][h],other]
    if prepared:es[pulse-1]['action']=['prepare',j,c['act'],0]
    es[-1].update(offer=[c['offer'],c['lane'],approved],action=['write',j,c['act'],0])
    return t,es
def recreate(key,block,serial):
    t=next(x for x in topics() if x['key']==key)
    c=list(blocks(t))[int(block)]
    return build(t,c,list(variants())[int(serial)])
def classify(t,es):
    s=fresh(t)
    for i,e in enumerate(es,1):
        z=update(s,e,t['permit'],i,i==len(es))
    truth=reference(t,es)[0]
    assert read(z)==truth==read(z,'GQLKAH')
    return z,truth
def intern(table,x):return table.setdefault(x,len(table))
def conflicts(code,Y):
    # Oracle errors for forcing a class; ambiguous rows if a group has mixed classes.
    bins=np.bincount(code)
    err=[];mixed=[]
    for y in Y.T:
        pos=np.bincount(code,y,minlength=len(bins))
        err.append(int(np.minimum(pos,bins-pos).sum()))
        mixed.append(int(bins[(pos>0)&(pos<bins)].sum()))
    for y in (Y,Y[:,2:]):
        ix=y@(1<<np.arange(y.shape[1]))
        joint=np.bincount(code*32+ix,minlength=len(bins)*32).reshape(-1,32)
        err.append(int((bins-joint.max(1)).sum()))
        mixed.append(int(bins[(joint>0).sum(1)>1].sum()))
    return np.array([err,mixed])
def encode(feat):
    _,idx=np.unique(np.ascontiguousarray(feat).view(np.dtype((np.void,feat.dtype.itemsize*feat.shape[1]))).ravel(),return_inverse=True)
    return idx
def minimal(allsets):
    return [v for v in allsets if not any(b!=v and b&v==b for b in allsets)]
def letters(v):return ''.join(c for i,c in enumerate(FIELDS) if v&(1<<i)) or '-'
def witnesses(x,Y,meta,counter):
    # Find pairs differing in only one information group, keeping every other field fixed.
    for i,c in enumerate(FIELDS):
        prev={}
        for j,r in enumerate(x):
            key=tuple(np.delete(r,i))
            if key in prev:
                u=prev[key]
                for b in np.flatnonzero(Y[u]!=Y[j]):
                    axis=AXES[b];counter.setdefault((c,axis),dict(removed=c,query=axis,key=meta['key'],
                       block=meta['block'],left=u,right=j,y1=symbols(Y[u]),y2=symbols(Y[j])))
            else:prev[key]=j
def evaluate():
    panels=[];summaries=[];counter={}
    n=0;inputs=[]
    subsets=[(m,[j for j in range(7) if m&(1<<j)]) for m in range(128)]
    with (DATA/'matched.jsonl').open('w') as f:
        for t in topics():
            roots=set()
            for c in blocks(t):
                inputs.append(c);fields=[{} for _ in FIELDS];keys={m:{} for m in NAMES}
                x=[];Y=[];codes=defaultdict(list);rows=[];root=None
                for serial,v in enumerate(variants()):
                    u,es=build(t,c,v);z,y=classify(u,es)
                    if serial==0:root=base(u,z)
                    assert root==base(u,z)
                    feat=[intern(tab,z[k.lower()]) for tab,k in zip(fields,FIELDS)]
                    x.append(feat);Y.append(y)
                    for mode in NAMES:
                        codes[mode].append(intern(keys[mode],observation(u,es,z,mode)))
                    row=[t['key'],c['block'],serial,symbols(y)]
                    for label,r in views(u,es,z):
                        if label.endswith('?'):assert all(a in (-1,b) for a,b in zip(r,y))
                        row.append(symbols(r))
                    rows.append(row);n+=1
                assert root not in roots;roots.add(root)
                f.write(dump(dict(key=t['key'],block=c['block'],truth=[r[3] for r in rows],
                    predictions={lab:[r[4+i] for r in rows] for i,lab in enumerate(METHODS)}))+'\n')
                x=np.asarray(x,dtype=np.uint8);Y=np.asarray(Y,dtype=int)
                assert all(len(a)<256 for a in fields)
                witnesses(x,Y,c,counter)
                for mode,code in codes.items():
                    mat=conflicts(np.array(code),Y)
                    if mode in ('GPQKLH','GQLKAH'):assert not mat.any()
                    for i,axis in enumerate([*AXES,'J','DOR']):
                        panels.append(dict(key=t['key'],d=t['d'],block=c['block'],lag=c['lag'],view=NAMES[mode],
                                query=axis,n=len(Y),forced=mat[0,i],ambiguous=mat[1,i]))
                for m,ix in subsets:
                    idx=encode(x[:,ix]) if ix else np.zeros(len(Y),int)
                    # Search only needs existence of a conflict, not its class frequencies.
                    _,first=np.unique(idx,return_index=True)
                    bad=(Y!=Y[first[idx]]).any(axis=0)
                    summaries.append([t['d'],m,*bad,int(any(bad)),int(any(bad[2:]))])
            if t['i']==15:print(t['key'],n,flush=True)
    save(DATA/'blocks.jsonl',inputs)
    write(OUT/'conflict_blocks.csv',panels);write(OUT/'witness.csv',list(counter.values()))
    sm=np.array(summaries,int);sums=np.stack([sm[sm[:,0]==i,2:].reshape(-1,128,7).sum(0) for i in range(4)])
    folds=[];search=[]
    for j,label in enumerate([*AXES,'J','DOR']):
        for m in range(128):
            search.append(dict(query=label,groups=letters(m),n_groups=m.bit_count(),blocks_bad=sums[:,m,j].sum(),
                        **dict(zip(DOM,sums[:,m,j]))))
        for i,name in enumerate(DOM+['pooled']):
            train=sums[:,:,j].sum(0)-(sums[i,:,j] if i<4 else 0)
            for m in minimal([v for v in range(128) if not train[v]]):
                folds.append(dict(query=label,holdout=name,minimal=letters(m),groups=m.bit_count(),
                                failed_blocks=sums[i,m,j] if i<4 else 0))
    write(OUT/'sets.csv',search);write(OUT/'minimum.csv',folds)
    print('matched',n,'minima',[(a['query'],a['minimal']) for a in folds if a['holdout']=='pooled'])
METHODS=list(NAMES.values())+[NAMES[m]+'?' for m in ('GP','GPQK','GPQKL','GPQKH')]
if __name__=='__main__':evaluate()
