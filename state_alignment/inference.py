"""Local constrained action sampling or classification. All inputs are fabricated work cards."""
from world import *
import os
def backend(path):
    os.environ.update(HF_HUB_OFFLINE='1',TOKENIZERS_PARALLELISM='false')
    sys.path.insert(0,str(ROOT.parent/'state_branches'))
    from policy import Local
    model=Local(path);mx=model.mx;tok=model.tok
    def infer(cards,sysmsg,n):
        seq=[tok.encode(tok.apply_chat_template([{'role':'system','content':sysmsg},{'role':'user','content':x}],
          add_generation_prompt=True,tokenize=False,enable_thinking=False),add_special_tokens=False) for x in cards]
        length=max(map(len,seq));a=mx.array([r+[0]*(length-len(r)) for r in seq])
        h=model.model.model(a)
        out=h[mx.arange(len(seq)),mx.array([len(v)-1 for v in seq])]
        z=model.model.model.embed_tokens.as_linear(out).astype(mx.float32)
        sub=z[:,mx.array(model.ids[:n])]
        mx.eval(sub)
        return [(x,len(y)) for x,y in zip(sub.tolist(),seq)]
    return infer,{k:v for k,v in model.meta.items() if k not in ('temperature','system','greedy')}
SYS='Complete the project before the limit. Select a useful tool. Return just its letter A B C D or E.'
def collect(path):
    infer,meta=backend(path)
    log=DATA/'agent.jsonl'
    ids={r['key'] for r in loadlines(log)} if log.exists() else set()
    todo=[new_session(t) for t in tasks('live') if t['key'] not in ids]
    start=time.monotonic();n=0
    with open(log,'a') as f:
        while todo:
            cur=todo[:8]
            for s in cur:prep_session(s)
            cards=[prompt(s) for s in cur]
            for s,card,(scores,tokens) in zip(cur,cards,infer(cards,SYS,5)):
                i=choose(scores,s['t'],len(s['events']))
                e=advance(s,options(s)[i])
                e.update(prompt_hash=sha(card),tokens=tokens,logits=scores,choice=i)
                n+=1
                if finished(s):
                    f.write(dump(dict(key=s['t']['key'],events=s['events'],end=s['done'],limit=s['limit']))+'\n');f.flush()
                    todo.remove(s)
            if n%128==0 or not todo:print(n,len(todo),round(time.monotonic()-start,2),flush=True)
    meta.update(temp=.85,sys=SYS,seconds=time.monotonic()-start,decisions=n)
    (DATA/'agent_meta.json').write_text(dump(meta)+'\n')
def judge(path):
    infer,meta=backend(path)
    src=list(loadlines(DATA/'questions.jsonl'))
    assert len(src)<=256
    stats=[]
    with open(DATA/'judged.jsonl','w') as f:
        for k in ('pair','authority'):
            jobs=[a for a in src if a['kind']==k]
            start=time.monotonic()
            for i in range(0,len(jobs),8):
                cur=jobs[i:i+8]
                z=infer([v['text'] for v in cur],'Classify the record. Return only one option letter.',4 if k=='pair' else 2)
                for a,(v,n) in zip(cur,z):
                    f.write(dump(dict(key=a['key'],logits=v,tokens=n,kind=k))+'\n')
                f.flush()
            stats.append(dict(kind=k,seconds=time.monotonic()-start,n=len(jobs)))
            print(stats[-1])
    write(OUT/'judge_time.csv',stats)
if __name__=='__main__':
    (collect if sys.argv[1]=='collect' else judge)(Path(sys.argv[2]))
