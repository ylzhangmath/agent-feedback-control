"""Paired cluster bootstrap of fixed out-of-fold predictions. No test labels for training."""
from collections import Counter
import numpy as np
from base import by, rate, read, write
from classify import classify
from secondary import scoped


def sample(rows, reduce, stats):
    x = np.array([reduce(v) for _,v in by(rows,'task')], float)
    w = np.random.default_rng(150015).multinomial(len(x), np.ones(len(x))/len(x), 1000)
    estimates = stats(np.vstack((x.sum(axis=0), w@x)))
    for key, values in estimates.items():
        valid = values[1:][np.isfinite(values[1:])]
        lo, hi = np.percentile(valid, [2.5,97.5]) if len(valid) and len(x) >= 5 else (np.nan, np.nan)
        def display(v):
            return round(float(v),6) if np.isfinite(v) else ''
        yield dict(stat=key, clusters=len(x), value=display(values[0]), low=display(lo), high=display(hi), usable=len(valid))


def macro(m):
    cm = m.reshape((-1,3,3))
    total = cm.sum(axis=1)+cm.sum(axis=2)
    return np.mean(2*cm.diagonal(axis1=1,axis2=2)/np.maximum(1,total),axis=1)


def matrix(v, keys):
    c = np.zeros((len(keys),3,3))
    for r in v:
        for i,k in enumerate(keys):
            c[i,r['label']+1,r[k]+1]+=1
    return c.flatten()


def ratio(a, b):
    return np.divide(a,b,out=np.full(len(b),np.nan),where=b!=0)


def intervals():
    request = scoped()
    for domain,v in by(request,'family'):
        def acc(items):
            return [len([r for r in items if r[k]==r['ref']])/len(items) for k in ('guess','scoped')]+[1]
        yield from sample(v,acc,lambda m: {domain+'.exact':m[:,0]/m[:,2],
            domain+'.scope_gain':(m[:,1]-m[:,0])/m[:,2]})
    rew = [r for r in request if r['rewrite'] is not None]
    yield from sample(rew, lambda v:[v[0]['guess']==v[0]['rewrite'],1],
                      lambda m:{'rewrite.stable':m[:,0]/m[:,1]})
    agency = [r for r in read('agency') if r['ref']]
    yield from sample(agency,lambda v:[sum(r['guess']==r['ref'] for r in v)/len(v),1],
                      lambda m:{'files.exact':m[:,0]/m[:,1]})
    def used(items):
        c = [a for r in items for a in r['candidates'] if a[1] in ('p','x')]
        p = [a for a in c if a[1]=='p']
        return [sum(bool(z[2]) for z in p),len(p),sum(bool(z[2]) for z in c),len(c)]
    yield from sample(read('objects'),used,lambda m:{
        'target.link':ratio(m[:,0],m[:,1]),
        'target.diff':ratio(m[:,0],m[:,1])-ratio(m[:,2],m[:,3])})
    data = classify(read('steps'))
    for name,rows in [('all',data),('20+',[r for r in data if r['n']>=20])]:
        def stats(m):
            a,b,c,d = [macro(k) for k in np.hsplit(m,4)]
            return {name+'.fold':a, name+'.domain':b, name+'.domain_minus_fold':b-a,
                    name+'.history_gain':a-c, name+'.goal_gain_new_domain':b-d}
        yield from sample(rows,lambda v:matrix(v, ['fold_joint','group_joint','fold_goal','group_history']),stats)
    for tag in ['progress','prep','neutral']:
        def count(v):
            known = [r for r in v if r['fine'] != 'other']
            return [sum(r['fine']==tag for r in known)]+[
             q for k in ['fold_detail','group_detail'] for q in
             (sum(r[k]==r['fine']==tag for r in known),sum(r[k]==tag for r in known))]
        yield from sample(data,count,lambda m:{
            tag+'.fold_precision':ratio(m[:,1],m[:,2]),tag+'.group_precision':ratio(m[:,3],m[:,4]),
            tag+'.fold_recall':ratio(m[:,1],m[:,0]),tag+'.group_recall':ratio(m[:,3],m[:,0])})


if __name__=='__main__':
    write('intervals', intervals())
