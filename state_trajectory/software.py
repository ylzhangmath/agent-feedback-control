"""OpenHands endpoint-only check. Original messages are never executed or saved here."""
from followup import *
from extract import dump, stream
from features import history
import importlib.util
from collections import Counter
s=importlib.util.spec_from_file_location('pilotreader',BASE.parent/'state_pilot'/'extract.py')
old=importlib.util.module_from_spec(s)
s.loader.exec_module(old)
def extract_oh(path):
    with open(path,'rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==old.GEMINI_SHA
    counts={'warnings':Counter(),'tools':Counter()}
    with open(path,'rb') as f:
        for line in f:
            r=json.loads(line)
            ids={};ev=[]
            before=counts['tools']['finish']
            for w,c,rc,k in old.oh_events(r['messages'],counts):
                assert not(w and c)
                ev.append([w,c,rc,ids.setdefault(k,len(ids))])
            assert type(r['resolved'])==bool
            yield dict(task=r['instance_id'],sample=r['sample'],events=ev,passed=r['resolved'],
                       finish=int(counts['tools']['finish']>before))
    print(counts)
def software():
    d={};parts={};n=0;missing=0
    grades={(r['task'],r['repeat']):r for r in csv.DictReader(open(old.DATA/'outcomes.csv')) if r['source']=='openhands'}
    for row in stream('software'):
        n+=1;missing+=1-row['finish']
        rec=grades.pop((row['task'],str(row['sample'])))
        assert int(rec['observed_pairs'])==len(row['events']) and row['passed']==(rec['verdict']=='resolved')
        z=[];st=old.State()
        for t,ev in enumerate(row['events'],1):
            w,c,rc,key=ev
            st.observe(ev)
            bad=int(rc is not None and rc!=0)
            z.append((key,None,w+2*c,bad,0))
            if t%10 or t>=len(row['events']):continue
            _,r,f,p=history(z[-10:])
            for k,v in dict(y=int(row['passed'] and len(row['events'])<=t+10),
                            kind='openhands',task=row['task'],rid=str(n),step=t,finish=row['finish'],
                            phase='edit' if w else 'test' if c else 'other').items():
                d.setdefault(k,[]).append(v)
            fields=dict(b=[math.log(t),t/100],s=[w,c,bad,int(rc is None)],r=[r[j] for j in (0,2,4,5)],
                        f=f,p=p,h=list(st.snapshot().values()))
            for k,v in fields.items():parts.setdefault(k,[]).append(v)
    assert n==296 and not grades
    d={k:np.asarray(v) for k,v in d.items()}
    for k in ('rid','task','kind'):d['_'+k]=encode(d[k])
    parts={k:np.asarray(v) for k,v in parts.items()}
    models={'time':'b','S':'bs','SR':'bsr','SF':'bsf','SP':'bsp','L':'bsrfp','old':'bsh','old_L':'bshrfp'}
    pred=customcv(d,parts,{k:list(v) for k,v in models.items()})
    np.savez_compressed(OUT/'software_task_y.npz',**d,**pred,folds=split(d,'task'))
    print(n,missing,len(set(d['rid'])),len(set(d['task'])),len(d['y']),sum(d['y']))
    subsets=[('all',np.ones(len(d['y']),bool)),('finish_observed',d['finish']==1)]
    for p in sorted(set(d['phase'])):subsets.append((p,d['phase']==p))
    table=compare(d,pred,[('time','S'),('S','L'),('S','SR'),('S','SF'),('S','SP'),('S','old'),('old','old_L')],subsets=subsets)
    write(OUT/'software_contrasts.csv',table)
    for r in table:
        if r['section']=='all' or r['right']=='L':print(r['section'],r['left'],r['right'],*[round(r[k],5) for k in ['brier_left','brier_right','delta','lo','hi']])
if __name__=='__main__':
    if len(sys.argv)>1:dump('software',extract_oh(sys.argv[1]))
    software()

