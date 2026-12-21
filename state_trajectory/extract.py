"""Convert public observations to non-text event tuples; audit independently encoded scores."""
from work import *
from sources import FILES,verify
import gzip,sys,re,collections
DATA=BASE/'data';DATA.mkdir(exist_ok=True)
def stream(name):
    with gzip.open(DATA/(name+'.jsonl.gz'),'rt') as f:
        for line in f:yield json.loads(line)
def dump(name,rows):
    with gzip.GzipFile(filename=DATA/(name+'.jsonl.gz'),mode='wb',mtime=0,compresslevel=6) as f:
        for x in rows:f.write((pack(x)+'\n').encode())
def classify(action):
    v=action.strip(' \n\t`*.>').split(' ',1)[0]
    for i,words in enumerate(('look l examine inspect read inventory i help check task search list see survey','go move north west east south up down n e w s enter leave walk open close','take pick put get grab drop give insert transfer place add collect pour remove throw','use pour turn mix focus heat cool activate deactivate connect eat prepare slice dice cut cook chop switch clean wash boil freeze make apply sort light ignite','wait sleep z retry undo restart')):
        if v in words.split():return i
    return 5
BAD=re.compile(r"nothing happens|unknown action|not a valid|invalid (?:action|command)|not sure what you mean|don.t understand|can.t (?:see|do|go|take|find)|no known action|you cannot|no such|unrecognized|not possible|you need to .* first|ambiguous request|not understood|not recognized|action failed|no object")
WORD=re.compile('[a-z0-9]{3,}')
def public(folder):
    import pyarrow.parquet as pq
    audit={}
    for kind in FILES:
        p=folder/(kind+'.parquet');verify(p)
        cnt=collections.Counter()
        seen=set()
        def rows():
            for block in pq.ParquetFile(p).iter_batches(48,columns=['game','transcript_id','model','seed','agent_type','total_steps','turns','score','score_progression','max_score']):
                for row in block.to_pylist():
                    cnt['registered']+=1
                    key=row['transcript_id']
                    if key in seen:cnt['duplicate']+=1;continue
                    seen.add(key)
                    z=json.loads(row['turns'])
                    n=row['total_steps']
                    if len(z)!=2*n+1 or not 0<n<=100 or z[0]['role']!='environment':
                        cnt['unpaired']+=1;continue
                    pairs=list(zip(z[1::2],z[2::2]))
                    if not all(a['role']=='agent' and o['role']=='environment' and a['step']==o['step']==i for i,(a,o) in enumerate(pairs,1)):
                        cnt['order']+=1;continue
                    sc=[o['score_at_step'] for a,o in pairs]
                    if not all(isinstance(x,(int,float)) and math.isfinite(x) for x in sc):cnt['invalid']+=1;continue
                    changes=[(i+1,x) for i,x in enumerate(sc) if not i or sc[i-1]!=x]
                    if changes!=[(x['step'],x['score']) for x in json.loads(row['score_progression'])] or sc[-1]!=row['score']:
                        cnt['badscore']+=1;continue
                    goal=str(z[0]['content']).lower()
                    g=set(WORD.findall(goal))
                    acts={};obs={};ev=[]
                    for (a,o),val in zip(pairs,sc):
                        cmd=' '.join(str(a['content']).lower().split())
                        reply=' '.join(str(o['content']).lower().split())
                        bad=int(bool(BAD.search(reply[:320])))
                        typ=classify(cmd)
                        ev.append([acts.setdefault(cmd,len(acts)),obs.setdefault(reply,len(obs)),typ,bad,val,
                                   min(len(cmd),2000),min(len(reply),3000),len(g.intersection(WORD.findall(cmd[:256]))),len(g.intersection(WORD.findall(reply[:512])))])
                    cnt['paired']+=1;cnt['steps']+=n;cnt['at100']+=int(n==100)
                    cnt['before_or_at10']+=int(n<=10)
                    yield dict(k=kind,task=row['game'],rid=sha(key)[:20],seed=row['seed'],agent=row['model'],
                               react=int(row['agent_type']=='react'),init=[len(goal),len(g)],events=ev,cap=100)
            print(kind,dict(cnt),flush=True)
        dump(kind,rows())
        audit[kind]=dict(cnt)
    (DATA/'public_audit.json').write_text(json.dumps(audit,indent=2)+'\n')
def replay(name):
    count=collections.Counter()
    pilot=name=='pilot'
    projects={(w.key,w.run):w for w in tasks(pilot)}
    for r in map(json.loads,(BASE/(name+'.jsonl')).read_text().splitlines()):
        w=projects.pop((r['key'],r['run']))
        assert r['limit']==w.limit
        ev=[];snaps=[];marks=[];act={};obs={}
        for t,(prompt,tokens,scores,support,index,choice,receipt,h) in enumerate(r['log']):
            assert not w.finished() and t<w.limit and sha(w.prompt())==prompt
            assert list(w.menu()[index])==choice and index==select(scores,rng('choose',w.key,w.run,t).random())
            assert 0<=support<=1.00001 and len(scores)==5 and tokens>0
            desc=w.describe(choice)
            assert w.step(choice)==receipt and sha(w.snapshot())==h
            ref=assess(w,w.snapshot())
            board={i for i,k in enumerate(w.marks) if w.state[k]=='ok'}
            assert ref==board
            count['checked']+=1
            marks.append(sorted(ref))
            typ={'consult':0,'switch':1,'set':2,'reopen':3,'review':4,'plan':5}[choice[0]]
            feedback=(receipt,choice[1])
            ev.append([act.setdefault(desc,len(act)),obs.setdefault(feedback,len(obs)),typ,
                       int(receipt in ('conflict','unchanged')),len(board),w.state.count('ok')])
            if w.t%10==0 and not w.finished() and w.t<w.limit:
                j=w.focus;menu=w.menu()
                cur=[w.n,len(w.marks),len(board),len(board)/len(w.marks),w.state.count('ok')/w.n,
                     w.state.count('open'),w.state.count('conflict'),w.state.count('blocked'),len(w.notes),
                     int(j in w.notes),j/w.n,len(w.nodes[j][1]),int(w.state[j]=='conflict'),int(j in w.marks),
                     int(any(c[0]=='switch' for c in menu)),int(any(c[0]=='reopen' for c in menu))]
                # Coarse view + detailed view: no record of which option is the correct one.
                rich=[1 if s=='ok' else -1 if s=='conflict' else .5 if s=='open' else 0 for s in w.state]+[0]*(25-w.n)
                rich+=[{'set':1,'consult':2,'switch':3,'review':4,'reopen':5,'plan':6}[c[0]] for c in menu]
                snaps.append([w.phase(),cur,rich])
        assert w.finished() or w.t==w.limit
        assert r['export']==w.snapshot()
        count['n']+=1;count['success']+=w.finished()
        yield dict(k=w.kind,task=w.key,rid=w.key+'.'+str(w.run),agent='Qwen3',cap=w.limit,
                   events=ev,snaps=snaps,marks=marks,passed=int(w.finished()))
    assert not projects
    print(name,dict(count),flush=True)
if __name__=='__main__':
    for name in sys.argv[1:]:
        if name in ('pilot','executions'):dump(name,replay(name))
        else:public(Path(name))
