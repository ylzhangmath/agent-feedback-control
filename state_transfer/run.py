"""One locked experiment, one report family. No policy rollouts here."""
from channels import cost,pressure
from transfer import *


def software(tables):
    rows=[]
    for z in r.compressed(REPO/'state_trajectory/data/software.jsonl.gz'):
        if len(z['events'])<=10:
            continue
        events=z['events'][:10]
        x=np.array([[w,c,int(rc not in (0,None)),int(rc is None)] for w,c,rc,_ in events])
        rows.append((z['task'],z['task'].rsplit('-',1)[0],z['passed'],
              [*x[-1],*x.sum(0),10-len(set(v[-1] for v in events))],signatures(z['events'])))
    unit,g,y,x,paths=zip(*rows)
    unit,g,y,x=map(np.array,(unit,g,y,x))
    y=y.astype(bool)
    q=np.full((3,len(y)),np.nan)
    for repo in sorted(set(g)):
        test=g==repo
        sig={v for i in np.flatnonzero(test) for v in paths[i]}
        tr=(~test)&np.array([not sig.intersection(h) for h in paths])
        ok=support(y[tr],unit[tr])
        if ok:
            q[0,test]=avg(y[tr])
            for b,n in enumerate((4,9),1):
                model=learn(x[tr,:n],y[tr],np.ones(tr.sum()))
                q[b,test]=score(model,x[test,:n])
        for z,name in zip(q,['rate','now','history']):
            tables['software'].append(dict(repo=repo,model=name,train=tr.sum(),**metrics(y[test],z[test])))
    key=dict(part='OHands',role=1,target='T')
    for z,name in zip(q,['rate','now','history']):
        tables['risk'].append(dict(**key,mode='retrain',layer=name,**metrics(y,z)))
    for i,j,k in [(1,0,'now/rate'),(2,0,'history/rate'),(2,1,'history/now')]:
        compare(tables,key,y,g,q[i],q[j],k)


def main(out,measure=False):
    r.OUT=out
    tables=defaultdict(list)
    times=[]
    for parts in ('ABC','SX'):
        data=dict(pool(parts,tables))
        for p,d in data.items():
            results=[]
            models=[]
            for j in range(4):
                q,h=predict(data,p,j,tables)
                for role in ([1,2] if d.public else [1]):
                    evaluate(p,d,j,role,q,tables)
                results.append(q)
                models.append(h)
            if measure:
                cost(p,d,models,times)
            if p=='C':
                pressure(d,models,results,tables,times)
            print('audited',p,len(d.sizes),'runs',len(d.x),'steps',flush=True)
    software(tables)
    for name,rows in tables.items():
        r.table(name,rows)
    if measure:
        r.OUT=ROOT
        r.table('timing',times)


if __name__=='__main__':
    main(OUT,True)
