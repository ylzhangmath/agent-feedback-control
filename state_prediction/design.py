"""Feature blocks, including a strict past-only buffer. No future/horizon parameters here."""
from collections import defaultdict
import numpy as np
from streams import DOM, U, NA, r

CORE='identity E M2 M5 M6'.split()
EXTRA='M3 M4 D02 D03 D04 D05 D06 D15'.split()
MEM=['movement','action','repeat']
OPS=['write','prepare','inspect','set','consult','switch','reopen','review','plan']


def count_delta(z):
    if 'score' in z:
        return [max(z['delta'],0),max(-z['delta'],0)]
    if z['M2']==U:
        return [0]*6
    return [len(ids) for pair in z['M2'] for ids in pair]


def history_row(z):
    vals=count_delta(z)
    missing=z.get('M2')==U
    pos,neg=sum(vals[::2]),sum(vals[1::2])
    if 'score' in z:
        prep,err=z['prep'],z['error']
        ops=list(range(6))
    else:
        prep,err=z['M3']=='prep',z['M3']=='harm'
        ops=OPS
    flag=z.get('D06',0)>0
    return ([*vals,missing],[prep,z.get('M3')==U]+[z['op']==op for op in ops],
            [flag,err],[pos,neg,missing,prep,err,flag])


def memory(rows,limit):
    a=rows[-limit:]
    out={}
    for j,name in enumerate(MEM):
        block=[v[j] for v in a]
        out[name]=[sum(x[i] for x in block) for i in range(len(rows[0][j]))]
    return out


def encode(head,z,n,prev):
    k,cap=head['k'],head['cap']
    frac=k/cap
    parts={'clock':[cap,cap-k,frac,frac**2,n]+[head['d']==d for d in DOM]+[z.get('mode',0)]}
    if 'score' in z:
        count=z['score']
        parts.update(M2=count_delta(z),D02=[z['D02']],D05=[z['D05']],D06=[z['D06']>0,z['D06']>1],
                     M3=[z['prep']],M4=[],M5=[],M6=[],D03=[],D04=[],D15=[],identity=[],E=[])
    else:
        unknown=z['M1']==U
        count=z['lo'] if unknown and z['lo']==z['hi'] else None if unknown else len(z['M1'])
        passed=[] if unknown else z['M1']
        parts['identity']=[j in passed for j in range(9)]
        parts['E']=[unknown,z.get('gaps',0),z.get('hi',0)-z.get('lo',0),
            z['lo'] if unknown else 0,z['hi'] if unknown else 0,
            len(z['yes']) if unknown else 0,len(z['maybe']) if unknown else 0]
        parts['M2']=[z['M2']==U]+count_delta(z)
        parts['M3']=[z['M3']==v for v in ['prep','harm',U]]
        for key in ('M4','M5','M6','D03','D04'):
            v=z[key]
            # applicability is separate from a known positive/negative result
            parts[key]=[v!=NA,v==U,v==0]
        parts['applicable']=[z['M6']!=NA]
        parts['permission']=[z['M6']==U,z['M6']==0]
        parts['D02']=[z.get('D02',0)]
        parts['D15']=[z['D15']==U,0 if z['D15']==U else len(z['D15'])]
        g,h=z.get('D05',(0,0))
        parts['D05']=[g,h==U,0 if h==U else h]
        parts['D06']=[z.get('D06',0)>0,z.get('D06',0)>1]
        parts['detail']=[j in vals for pair in z['M2'] for vals in pair for j in range(9)] if z['M2']!=U else [0]*54
    parts['progress']=[count is None,0 if count is None else count,
                       0 if count is None else count/n,0 if count is None else (count/n)**2]
    past=prev[-10:]
    tmp=past or [history_row(z)]
    for length in [3,10]:
        summary=memory(tmp,length)
        for name,v in summary.items():
            parts[name+('3' if length==3 else '')]=v if past else [0]*len(v)
    parts['order']=[x for v in reversed(past) for x in v[3]]+[0]*6*(10-len(past))
    return parts


class Matrix:
    def __init__(self,items):
        xs=defaultdict(list)
        headers=[]
        responses=[]
        last=None
        for h,y,frames,i,n in items:
            assert h['k']==i+1
            if last!=h['rid']:
                last=h['rid']
                j=0
                cache=[]
            assert i>=j
            cache.extend(history_row(z) for z in frames[j:i])
            cache=cache[-10:]
            j=i
            features=encode(h,frames[i],n,cache)
            for name,v in features.items():
                xs[name].append(v)
            headers.append(h)
            responses.append(y)
        self.meta={name:np.array([x[name] for x in headers]) for name in headers[0]}
        self.y={name:np.array([x[name] for x in responses],dtype='i1') for name in responses[0]}
        self.x={key:np.asarray(v,dtype=np.float32) for key,v in xs.items()}
        assert len(set(zip(self.meta['rid'],self.meta['k'])))==len(headers)
        self.cluster=np.unique(self.meta['task'],return_inverse=True)[1]
        self.run=np.unique(self.meta['rid'],return_inverse=True)[1]
        self.phases=np.minimum(2,3*(self.meta['k']-1)//self.meta['cap'])
        self.fold=self.meta['split'].copy()
        if (self.fold<0).all():
            import hashlib
            tasks=sorted(set(self.meta['task']),key=lambda v:hashlib.sha256(('r19/'+v).encode()).digest())
            folds={v:i%4 for i,v in enumerate(tasks)}
            self.fold=np.array([folds[v] for v in self.meta['task']])
        assert len(set(zip(self.cluster,self.fold)))==len(set(self.cluster))
        assert len(set(zip(self.run,self.cluster)))==len(set(self.run))

    def weight(self,ix):
        run,task=self.run[ix],self.cluster[ix]
        w=1./np.bincount(run)[run]
        w/=np.bincount(task,w)[task]
        return w/w.sum()


def menus(matrix,principal,transfer):
    base=['clock','progress']
    core=base+CORE
    full=core+EXTRA
    hist=full+MEM
    specs=dict(simple=base,full=full,hist=hist)
    if principal and not transfer:
        specs.update(time=['clock'],core=core,short=full+[n+'3' for n in MEM],ordered=hist+['order'],
                     simple_hist=base+MEM)
        if 'detail' in matrix.x:
            specs['detail']=full+['detail']
        for block in CORE+EXTRA+MEM:
            if not np.any(np.ptp(matrix.x[block],axis=0)):
                continue
            start=hist if block in MEM else full
            specs['no_'+block]=[k for k in start if k!=block]
            if block not in MEM:
                specs['only_'+block]=base+[block]
        if 'applicable' in matrix.x:
            specs['with_scope']=base+['applicable']
            specs['with_license']=base+['applicable','permission']
        specs['strong_simple']=base
        specs['strong_full']=full
        specs['strong_hist']=hist
    return specs
