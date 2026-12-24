"""Read-only prefix projection, action-value fit and held-task evaluation."""
from arena_fc import *
sys.path.insert(0,str(REPO/'state_warning'))
import source22 as source
from cost22 import params,joint
from warning import dataset,Risk,FULL
from scores import fit,score
from observe import update
sys.path.insert(0,str(ROOT))

OUT=ROOT/'r29'
BLOCKS='bglahtr'
GROUPS=dict(basic='b',risk='f',slack='s',now='bgla',memory='bglah',full=BLOCKS)
for letter in BLOCKS:
    GROUPS['no_'+letter]=BLOCKS.replace(letter,'')


def prior():
    old,more,dev=source.events.archive()
    p='C'
    stages=[old[p]+more[p],dev[p],source.prior.replay(p),source.replay(p)]
    par=params(p,stages)
    tr=Risk(dataset(p,stages)[0],'regress')
    risk=fit(tr.x(FULL),tr.y)
    cut=next(float(z['cut']) for z in read(source.OUT,'alerts')
             if (z['part'],z['model'],z['event'],z['pct'])==('C','joint','regress','90'))
    return dict(parameters=[[a.tolist() for a in m] for m in (par,risk)],cut=cut)


class Reader:
    def __init__(self,model):
        self.par,self.warning=([np.array(v) for v in vs] for vs in model['parameters'])
        self.cut=model['cut']
        self.cache=dict(passed=set(),gap=0,rep=[],past=[])
        self.trend=[0.]*9
        self.alert=[0.,0.,0.]

    def receive(self,d,k,cap,goal,ev,z):
        f=update({'g':goal},self.cache,ev,8,cap,z)[0]
        f['trend']=self.trend=list(map(float,joint(self.par,'C',z,k,cap,c.DOM[d],8)))
        risk=float(score(self.warning,np.array([v for key in FULL for v in f[key]])))
        self.alert=[1.,risk,int(risk>=self.cut)]


def public(x,z,reader):
    j=x['j']
    missing=len(x['bad'])
    possible=int(j in x['bad'])
    slack=x['b']-1-missing+possible
    return dict(b=[len(x['passed']),x['b']],g=[missing,possible,x['fan'][j],
                max((x['fan'][i] for i in x['bad'] if i!=j),default=0),len(x['undo'])],
                l=[x['fit'],x['changed'],x['peer'],sum(a!=b for a,b in zip(x['g'],x['p'][0]))],
                a=[x['danger'],int(x['proposed'][0]=='prepare'),int(bool(x['card']))],
                h=[1,z['D02'],z['D05'][0],z['D06'],int(z['M3']=='prep'),int(z['M3']=='harm'),
                   sum(len(pair[1]) for pair in z['M2'])] if z else [0]*7,
                t=reader.trend,r=reader.alert,f=[reader.trend[0],1-reader.trend[-1] if reader.trend[0] else 0],
                s=[slack,int(slack<0)])


def vector(row,method):
    return [v for key in GROUPS[method] for v in row['f'][key]]


def train(rows,method):
    result={}
    for a in ACTIONS:
        sub=[z for z in rows if a in z['menu']]
        n=Counter(z['task'] for z in sub)
        if len(n)<10:continue
        x=np.array([vector(z,method) for z in sub],float)
        y=np.array([z['y'][a]-z['y']['C'] if a!='C' else 1-z['y']['C'] for z in sub])
        w=np.array([1/(len(n)*n[z['task']]) for z in sub])
        mu=w@x
        sd=np.sqrt(w@(x-mu)**2)
        sd[sd<1.e-8]=1
        X=(x-mu)/sd
        beta=np.linalg.solve((w*X.T)@X+.05*np.eye(X.shape[1]),(w*X.T)@y)/sd
        result[a]=[float(w@y-mu@beta),*beta.tolist()]
    return result


def choose(row,method,models,price=1.):
    vals=[1.,*vector(row,method)]
    model=models[method]
    pred={a:sum(i*j for i,j in zip(vals,model[a],strict=True)) for a in row['menu'] if a in model}
    failure=max(0.,min(1.,pred.pop('C')))
    scores=sorted(((v-price*COST[a],a) for a,v in pred.items()),reverse=True)
    status='release'
    if not scores and len(row['menu'])>1:
        status='unknown'
    elif scores and scores[0][0]>.01:
        status='unknown' if len(scores)>1 and scores[0][0]-scores[1][0]<=.01 else 'act'
    return (scores[0][1] if status=='act' else 'C'),status,failure,dict((a,v) for v,a in scores)


def anchors(pre):
    labels=defaultdict(dict)
    for v in read(ROOT/'r28','points'):
        if int(v['legal']):
            labels[v['task'],int(v['k'])][v['arm']]=int(v['passed'])
    rows=[]
    for job in jobs(28,32):
        w=World(job)
        reader=Reader(pre)
        for k in range(1,37):
            x=w.step_in()
            if k in (12,24,33):
                y=labels.pop((w.key,k))
                assert set(y)==set(x['menu'])
                rows.append(dict(task=w.key,d=w.d,fold=int(w.key[-3:])%8,k=k,menu=list(x['menu']),
                               f=public(x,w.z,reader),y=y))
            w.commit('C')
            reader.receive(w.d,k,w.cap,w.s['g'],w.events[-1]['ev'],w.z)
    assert not labels
    return rows


def pick(z,name,models):
    if name=='C':return 'C','off',0.,None
    if name in GROUPS:
        a,status,q,_=choose(z,name,models)
        fee=CHECK+STATE+VALUE+(PRED if set('trf')&set(GROUPS[name]) else 0.)
        return a,status,fee,q
    a='C'
    if name=='random' and len(z['menu'])>1:
        a=c.rng(z['task'],z['k'],'pick').choice(z['menu'][1:])
    if name=='rule' and z['f']['a'][0] or name=='L' and 'L' in z['menu']:
        a='L'
    return a,'release' if a=='C' else 'act',CHECK+(STATE if name=='random' else 0.),None


def evaluate(rows,split,check=False):
    out=[]
    for group in sorted({z[split] for z in rows}):
        training=[z for z in rows if z[split]!=group]
        testing=[z for z in rows if z[split]==group]
        assert not {z['task'] for z in training}&{z['task'] for z in testing}
        models={name:train(training,name) for name in GROUPS}
        if check:
            noise=[dict(z,y={a:1-v for a,v in z['y'].items()}) if z[split]==group else z for z in rows]
            assert all(train([z for z in noise if z[split]!=group],name)==models[name] for name in GROUPS)
        for z in testing:
            online={k:z[k] for k in ('task','k','menu','f')}
            y=z['y']
            oracle=max(y[a]-COST[a] for a in y)
            rs={}
            for name in ['C','L','random','rule',*GROUPS]:
                a,status,fee,q=pick(online,name,models)
                expense=COST[a]+fee
                delta=y[a]-y['C']
                gain=delta-expense
                rs[name]=dict(task=z['task'],d=z['d'],k=z['k'],split=split,name=name,a=a,
                          unknown=int(status=='unknown'),active=int(a!='C'),y=y[a],gain=gain,cost=expense,
                          regret=oracle-y[a]+expense,rescue=int(delta>0),harm=int(delta<0),
                          flat=int(a!='C' and delta==0),miss=int(oracle>y['C'] and delta<=0),
                          chance=int(oracle>y['C']),brier=(1-y['C']-q)**2 if q is not None else '')
            for v in rs.values():
                for name in ['rule','full','memory']:
                    v[name]=v['gain']-rs[name]['gain']
                out.append(v)
    return out


def summarize(rows):
    for name in dict.fromkeys(z['name'] for z in rows):
        d=[v for v in rows if v['name']==name]
        totals={k:sum(v[k] for v in d) for k in ['y','active','flat','harm','rescue','miss','chance','unknown','cost']}
        div=lambda x,y: x/y if y else ''
        r=dict(split=d[0]['split'],name=name,**totals,success=totals['y']/len(d),
               ineffective=div(totals['flat'],totals['active']),hurt=div(totals['harm'],totals['active']),
               missed=div(totals['miss'],totals['chance']),coverage=1-totals['unknown']/len(d),
               per_cost=div(totals['rescue']-totals['harm'],totals['cost']),
               regret=np.mean([v['regret'] for v in d]),
               brier=np.mean([z['brier'] for z in d]) if name in GROUPS else '')
        for key in ['gain','rule','full','memory']:
            r.update({key+'_'+k:v for k,v in paired(d,key,29).items()})
        yield r


def main(out=OUT,check=False):
    pre=prior()
    rows=anchors(pre)
    frozen=dict(prior=pre,models={name:train(rows,name) for name in GROUPS})
    (out/'frozen.json').write_text(c.dump(frozen)+'\n')
    all_rows=[evaluate(rows,split,check) for split in ('fold','d')]
    write(out,'oof',all_rows[0]+all_rows[1])
    write(out,'performance',[v for group in all_rows for v in summarize(group)])
    store(out,'inputs',rows)


if __name__=='__main__':
    if 'verify' in sys.argv:
        from audit import same
        same(OUT,lambda out:main(out,True))
        for v in read(OUT,'oof'):
            assert v['a'] in ACTIONS
            assert int(v['unknown'])==0 or v['a']=='C'
    else:
        main()
