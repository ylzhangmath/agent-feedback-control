"""Prospective local inference only, network disabled. No LLM commands are executed."""
import os,time,argparse,sys
from work import *
def generate(modeldir,pilot):
    os.environ['HF_HUB_OFFLINE']='1'
    sys.path.insert(0,str(BASE.parent/'state_branches'))
    from policy import Local
    runner=Local(modeldir)
    mx=runner.mx
    def batch(texts):
        tok=runner.tok
        arr=[tok.encode(tok.apply_chat_template([{'role':'system','content':SYSTEM},{'role':'user','content':text}],
                add_generation_prompt=True,tokenize=False,enable_thinking=False),add_special_tokens=False) for text in texts]
        n=max(map(len,arr))
        x=mx.array([a+[0]*(n-len(a)) for a in arr])
        y=runner.model.model(x)
        y=y[mx.arange(len(arr)),mx.array([len(a)-1 for a in arr])]
        z=runner.model.model.embed_tokens.as_linear(y).astype(mx.float32)
        ll=z[:,mx.array(runner.ids)]
        sup=mx.sum(mx.softmax(z,axis=-1)[:,mx.array(runner.ids)],axis=-1)
        mx.eval(ll,sup)
        return list(zip(ll.tolist(),sup.tolist(),map(len,arr)))
    f=BASE/('pilot.jsonl' if pilot else 'executions.jsonl')
    done=set()
    if f.exists():
        done={(a['key'],a['run']) for a in map(json.loads,f.read_text().splitlines())}
    todo=[w for w in tasks(pilot) if (w.key,w.run) not in done]
    start=time.time()
    metadata=dict(runner.meta,temperature=.85,system=SYSTEM,batched=8)
    meta=BASE/'worker.json'
    if meta.exists():assert json.loads(meta.read_text())==metadata
    else:meta.write_text(json.dumps(metadata,indent=2)+'\n')
    with f.open('a') as out:
        records={}
        n=0
        while todo:
            cur=todo[:8]
            texts=[w.prompt() for w in cur]
            for w,text,(scores,support,tokens) in zip(cur,texts,batch(texts)):
                k=(w.key,w.run)
                u=rng('choose',*k,w.t).random()
                i=select(scores,u)
                choice=w.menu()[i]
                receipt=w.step(choice)
                records.setdefault(k,[]).append([sha(text),tokens,scores,support,i,choice,receipt,sha(w.snapshot())])
                n+=1
                if w.finished() or w.t==w.limit:
                    out.write(pack(dict(key=w.key,run=w.run,limit=w.limit,log=records.pop(k),export=w.snapshot()))+'\n')
                    out.flush()
                    todo.remove(w)
            if n//500!=(n-len(cur))//500 or not todo:print(n,'decisions',len(todo),'left',round(time.time()-start,2),'s',flush=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('model',type=Path)
    ap.add_argument('--pilot',action='store_true')
    a=ap.parse_args()
    generate(a.model,a.pilot)
