"""Rebuild strictly lagged features on the frozen R7 risk sets. No calls to any worker."""
from pathlib import Path
import sys, ast, re, collections, hashlib, json, math
import numpy as np
from zlib import crc32
HERE=Path(__file__).resolve().parent
R7=HERE.parent/'state_trajectory'
sys.path.insert(0,str(R7))
from extract import stream,replay,FILES
from work import tasks,sha
from features import history
from fit import split,load,onehot,weights,encode,write
from summarize import task_table,boot
DATA=HERE/'data'; DATA.mkdir(exist_ok=True)
OUT=HERE/'results'; OUT.mkdir(exist_ok=True)
LEVELS=['S0','S1','S2','S3']
SIZES={'executions':649,'public':158172,'software':1311}
def base(group):
    if group=='software':
        a=dict(np.load(R7/'results/software_task_y.npz'))
        d={k:a[k] for k in ['rid','kind','task','step','phase','y','_rid','_kind','_task']}
    else:d=load(group)
    assert len(d['y'])==SIZES[group]
    assert np.array_equal(split(d,'task'),np.load(R7/'results'/(group+'_task_y.npz'))['folds'])
    return d
def stack(*parts):return np.ascontiguousarray(np.column_stack(parts),dtype='f')
def sw_current(path):
    """Keep only coded structure/word counts at t. No execution, terminal labels or patch."""
    import software
    with path.open('rb') as f:assert hashlib.file_digest(f,'sha256').hexdigest()==software.old.GEMINI_SHA
    meta=[];words=[];audit=collections.Counter()
    def bits(text):
        out=np.zeros(16,int)
        for w in set(re.findall('[a-z0-9_]{3,}',text.lower()[:800])):
            k=crc32(w.encode())
            out[k%16]+=1 if (k//16)%2==1 else -1
        return out.tolist()
    with path.open('rb') as f:
        for r,line in zip(stream('software'),f,strict=True):
            raw=json.loads(line);pending={};t=0
            assert raw['instance_id']==r['task'] and raw['sample']==r['sample']
            for msg in raw['messages']:
                if msg['role']=='assistant':
                    for call in msg.get('tool_calls') or []:pending[call['id']]=call['function']
                if msg['role']!='tool':continue
                call=pending.pop(msg['tool_call_id'])
                name=call['name']
                if name=='finish':break
                t+=1
                if t%10 or t>=len(r['events']):continue
                o=msg['content']
                if isinstance(o,str):
                    try:o=ast.literal_eval(o)
                    except (SyntaxError,ValueError):o=json.loads(o)
                assert isinstance(o,dict)
                args=call['arguments']
                if isinstance(args,str):args=json.loads(args)
                assert list(software.old.classify(name,args,r['events'][t-1][2]))[:2]==r['events'][t-1][:2]
                # Only the invoked operation and returned tool content. Never read messages from the reasoning channel.
                cmd=str(args.get('command','')) if name in ('terminal','file_editor') else ''
                reply=str(o.get('content','')) if name in ('terminal','file_editor') else ''
                audit[name]+=1
                meta.append([int(name==k) for k in ('terminal','file_editor','task_tracker')]+
                    [int(bool(o.get('is_error'))),math.log1p(len(cmd)),math.log1p(len(reply)),
                     math.log1p(reply.count('\n')),int(cmd=='view'),int('git diff' in cmd),int(not reply)])
                words.append(bits(cmd)+bits(reply)+[int(w in reply.lower()) for w in
                    ['passed','error','fail','warning','success','traceback','edited','not found']])
            assert t==len(r['events'])
    assert len(meta)==SIZES['software']
    print('encoded software current receipts',dict(audit))
    np.savez_compressed(DATA/'sw_now.npz',meta=np.array(meta,'f'),words=np.array(words,'f'))
def board(w):
    # Uses only the current workboard, frozen graph and materialized values.
    s=w.state
    todo=[j for j in range(w.n) if s[j]!='ok']
    parents=[n[1] for n in w.nodes]
    active=[i for i in w.marks if s[i]!='ok']
    assert active
    missing=lambda j:sum(s[k]!='ok' for k in parents[j])
    dep=[missing(k) for k in active]
    # Transitive open ancestors of each unfinished milestone
    need=[]
    for j in range(w.n):
        need.append(({j} if s[j]!='ok' else set()).union(*(need[k] for k in parents[j])))
    remaining=[len(need[k]) for k in active]
    return [sum(x==0 for x in dep),sum(x==1 for x in dep),sum(dep),min(remaining),
            sum(remaining)/len(active),sum(w.focus in need[k] for k in active),
            sum(w.values[k] is not None and s[k]=='blocked' for k in todo),
            sum(w.values[k] is None for k in todo),sum(k in w.notes for k in todo),
            sum(s[k]=='conflict' for j in active for k in parents[j]),
            int(min(remaining)==1),int(min(remaining)<=2),int(min(remaining)<=3),
            int(len(todo)<=3),int(len(todo)<=10)]
def local_current():
    work={(w.key,w.run):w for w in tasks(False)}
    details={};prior={}
    for r in map(json.loads,(R7/'executions.jsonl').read_text().splitlines()):
        w=work.pop((r['key'],r['run']))
        rid=w.key+'.'+str(w.run)
        for t,e in enumerate(r['log'],1):
            if t%10==0:
                prior[rid,t]=[w.state.count('ok')/w.n,sum(w.state[k]=='ok' for k in w.marks),
                   w.state.count('blocked'),w.state.count('conflict'),int(w.focus in w.marks),w.focus/w.n]
            assert w.step(e[5])==e[6] and sha(w.snapshot())==e[7]
            if t%10==0 and t<len(r['log']):details[rid,t]=board(w)
    assert not work
    return details,prior
def oldview(e):
    v=e[4]
    return [math.asinh(v),int(v>0),int(v<0),int(v==0)]
def block(seq,group,k):
    old=seq[-k:]
    assert len(old)==k
    g,r,f,p=history(old)
    if group=='software':
        r=[r[j] for j in (0,2,4,5)]
        p=[p[1],p[2],p[-1]]
    out={'F':f if k>1 else [old[-1][3]],'P':p if k>1 else p[:-1]}
    if k>=3:
        out['R']=r
        if group!='software':out['G']=g
    return out
def streams(group):
    for name in (FILES if group=='public' else [group]):
        for num,row in enumerate(stream(name),1):
            if group=='software':
                row.update(rid=str(num))
                row['events']=[[a,None,w+2*c,int(v is not None and v!=0),0,int(v is None)] for w,c,v,a in row['events']]
            yield row
def build(group):
    d=base(group); n=len(d['y'])
    blocks={}
    if group=='executions':
        assert list(stream(group))==list(replay(group))
        details,prior=local_current()
    def put(key,x):
        if key not in blocks:blocks[key]=np.empty((n,len(x)),dtype='f')
        blocks[key][i]=x
    i=0
    for row in streams(group):
        events=row['events']
        for t in range(10,len(events),10):
            assert (row['rid'],t,row['task'])==(d['rid'][i],d['step'][i],d['task'][i])
            # Deliberately exclude the current event t. Event 1 has index zero.
            prev=events[t-10:t-1]
            assert len(prev)==9
            if group=='executions':
                put('Z',prior[row['rid'],t]);put('rich',details[row['rid'],t])
            elif group=='public':put('Z',oldview(prev[-1]))
            else:
                a=events[t-1];put('sw',[a[2]==1,a[2]==2,a[3],a[5]])
            for k in (1,3,5,9):
                for key,v in block(prev,group,k).items():put(key+str(k),v)
            i+=1
    assert i==n
    if group=='software':
        sw=np.load(DATA/'sw_now.npz')
        obs=[stack(np.log(d['step']),d['step']/100),blocks.pop('sw'),sw['meta'],sw['words']]
    else:
        kw=stack(onehot(d['_kind']),onehot(d['_agent']))
        if group=='executions':
            b,c=d['B'],d['C']
            obs=[stack(kw,b[:,:5],c[:,:9]),stack(c[:,9:12],d['V']),stack(b[:,5:],c[:,12:]),blocks.pop('rich')]
        else:
            c=d['C']
            obs=[stack(kw,d['B'],c[:,:7],c[:,9:11]),stack(c[:,7:9],c[:,11:]),d['V'],
                 np.load(R7/'data/sketch.npz')['sketch'].astype('f')]
        # scalar summaries, from strictly previous scores
        blocks['age']=blocks['G9'][:,3:4]
        blocks['rise']=blocks['G9'][:,:1]
    for j,a in enumerate(obs):blocks['x'+str(j)]=a
    assert all(np.isfinite(v).all() and len(v)==n for v in blocks.values())
    np.savez_compressed(DATA/(group+'.npz'),**blocks)
    print(group,n,{k:v.shape[1] for k,v in blocks.items()},flush=True)
if __name__=='__main__':
    for g in sys.argv[1:]:
        if g in SIZES:build(g)
        else:sw_current(Path(g))
