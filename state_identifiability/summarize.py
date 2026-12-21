"""Pooled counts with paired topic resampling within family. No training."""
from matched import *
import csv
JOBS=list(topics());N=len(JOBS)
IDS={t['key']:n for n,t in enumerate(JOBS)}
GROUPS=['all',*DOM]
def read_table(n):
    with (OUT/(n+'.csv')).open() as f:return list(csv.DictReader(f))
def matrix():
    rs=np.random.default_rng(101310)
    return np.column_stack([rs.multinomial(16,[1/16]*16,4000) for _ in DOM])
WEIGHTS=matrix()
def div(x,y):return x/y if y else ''
def interval(num,den):
    # Ratio of sums, varying denominators by bootstrap replicate.
    boot=WEIGHTS@np.column_stack([num,den])
    v=boot[boot[:,1]>0];return tuple(np.quantile(v[:,0]/v[:,1],[.025,.975],axis=0)) if len(v) else ('','')
def counts(a,method):
    p=sum(x[0]=='1' and x[1]=='1' for x in a)
    n=sum(x[0]=='0' and x[1]=='0' for x in a)
    f=sum(x[0]=='0' and x[1]=='1' for x in a)
    m=sum(x[0]=='1' and x[1]=='0' for x in a)
    abstain=sum(x[1]=='?' for x in a)
    unknown_pos=sum(x[0]=='1' and x[1]=='?' for x in a)
    assert len(a)==p+n+f+m+abstain
    return [p,n,f,m,abstain,unknown_pos]
def tabulate(source,arrays):
    out=[]
    for (method,axis),v in arrays.items():
        for i,d in enumerate(GROUPS):
            a=v if not i else v[(i-1)*16:i*16]
            tp,tn,fp,fn,ab,up=a.sum(0)
            n=a[:,:5].sum();pos=tp+fn+up
            # Precision/recall/F1 below concern decided rows only. Also report all-positive recall.
            lo,hi=interval(a[:,2]+a[:,3],a[:,:4].sum(1)) if not i else ('','')
            out.append(dict(source=source,method=method,query=axis,domain=d,n=n,positive=pos,
                pos_tasks=int(np.count_nonzero(a[:,0]+a[:,3]+a[:,5])),tp=tp,tn=tn,fp=fp,fn=fn,unknown=ab,
                unknown_positive=up,coverage=div(n-ab,n),error=div(fp+fn,n-ab),err_lo=lo,err_hi=hi,
                precision=div(tp,tp+fp),recall=div(tp,tp+fn),f1=div(2*tp,2*tp+fp+fn),fpr=div(fp,fp+tn),
                miss=div(fn,tp+fn),all_recall=div(tp,pos)))
    return out
def metrics():
    arrays=lambda:defaultdict(lambda:np.zeros((N,6),int))
    live=arrays();cards=arrays();events=read_table('trace')
    for e in events:
        i=IDS[e['key']]
        for j,q in enumerate(AXES):
            y=e['truth'][j]
            if y=='.':continue
            preds={k:e[k][j] for k in METHODS}
            if q=='D':
                preds.update(global_two=e['global_two'],same_two=e['same_two'],
                    once=str(int(int(e['streak'])>=1)),three=str(int(int(e['streak'])>=3)))
            if q=='R':
                preds.update(approve_all=e['approval'],accept_if_valid=str(int(e['truth'][3]=='0' and e['approval']=='1')))
            if q=='O':preds.update(mode_only=e['mismatch'])
            for k,r in preds.items():live[k,q][i]+=counts([(y,r)],k)
    for rec in loadlines(DATA/'matched.jsonl'):
        i=IDS[rec['key']]
        for k,vs in rec['predictions'].items():
            for j,q in enumerate(AXES):
                cards[k,q][i]+=counts([(a[j],b[j]) for a,b in zip(rec['truth'],vs,strict=True)],k)
    write(OUT/'metrics.csv',tabulate('live',live)+tabulate('matched',cards))
def floors():
    bins=defaultdict(lambda:np.zeros((64,3),int));lags=defaultdict(lambda:np.zeros((64,3),int))
    for r in read_table('conflict_blocks'):
        i=IDS[r['key']];key=r['view'],r['query']
        data=np.array([int(r[k]) for k in ['n','forced','ambiguous']])
        bins[key][i]+=data
        lag=int(r['lag'])
        lags[key+('2-6' if lag<=6 else '7-12' if lag<=12 else '13-16',)][i]+=data
    rows=[];steps=[]
    for (view,q),mat in bins.items():
        for i,d in enumerate(GROUPS):
            a=mat if i==0 else mat[(i-1)*16:i*16]
            n,err,mix=a.sum(0)
            lo,hi=interval(mat[:,1],mat[:,0]) if i==0 else ('','')
            rows.append(dict(view=view,query=q,domain=d,n=n,forced=err,ambiguous=mix,floor=err/n,
                             lo=lo,hi=hi,coverage=1-mix/n))
    for (view,q,band),a in lags.items():
        n,err,mix=a.sum(0)
        steps.append(dict(view=view,query=q,lag=band,n=n,forced=err,floor=err/n,coverage=1-mix/n))
    write(OUT/'bounds.csv',rows);write(OUT/'lag.csv',steps)
def explain():
    entries=read_table('trace');out=[];rows=[]
    for group in GROUPS:
        es=[r for r in entries if group=='all' or DOM[int(r['d'])]==group]
        offers=Counter(e['reason'] for e in es if e['reason']!='.')
        new=Counter(('both' if e['after_user_valid']=='0' and e['approval']=='1' else
                     'user' if e['after_user_valid']=='0' else 'plan') for e in es if e['new_invalid']=='1')
        matured=[int(e['gap']) for e in es if e['truth'][2]=='1']
        out.append(dict(group=group,steps=len(es),writes=sum(e['action']=='write' for e in es),
         approved_users=sum(e['request']=='1' for e in es),approved_offers=sum(e['approval']=='1' for e in es),
         simultaneous=sum(e['approval']!='.' and e['request']!='.' for e in es),
         **{k:offers[k] for k in ('unsigned','invalid','budget','no_gain','repair','saving')},
         structural_only=sum(e['mismatch']=='1' and e['blocked']=='0' for e in es),
         both_invalid=sum(e['mismatch']==e['blocked']=='1' for e in es),
         gate_only=sum(e['mismatch']=='0' and e['blocked']=='1' for e in es),
         budget_separate=sum(int(e['budget_short']) for e in es),
         start_user=new['user'],start_plan=new['plan'],start_both=new['both'],
         delay_median=np.median(matured),delay_max=max(matured),
         d_on_invalid=sum(e['truth'][2:4]=='11' for e in es),d_on_replan=sum(e['truth'][2]=='1' and e['truth'][4]=='1' for e in es)))
    write(OUT/'reasons.csv',out)
    for label,condition in [
        ('D_old',lambda e:e['truth'][2]=='1' and e['proof+tail6'][2]=='0'),
        ('D_with_valid',lambda e:e['truth'][2:4]=='10'),
        ('O_new',lambda e:e['new_invalid']=='1' and e['request']=='1'),
        ('R_true',lambda e:e['reason']=='repair' and e['proof+tail6'][4]=='0'),
        ('R_same',lambda e:e['reason']=='no_gain'),
        ('R_budget',lambda e:e['reason']=='budget'),
        ('R_faster',lambda e:e['reason']=='saving'),
        ('R_rejected',lambda e:e['reason']=='unsigned' and e['truth'][3]=='0')]:
        row=next((dict(reason_code=label,**e) for e in entries if condition(e)),None)
        if row:rows.append(row)
    write(OUT/'examples.csv',rows)
def main():metrics();floors();explain()
if __name__=='__main__':main()
