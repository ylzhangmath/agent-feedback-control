"""Run a model-controlled prefix, fork immutable snapshots, perform real and exhaustive tool rollouts."""
import csv,hashlib,itertools,json,math,random,sys,tempfile,time
from pathlib import Path
from lab import (ORDERS,CASES,SCENES,MASKS,BITS,PREP,OUT,prompt_pre,prep,act,grade,measure,
                 restore,build,perturb,summary,files,prompt,sha,pack)
from policy import Policy,Local,sample

def common_prefix(work,pol):
    build(work)
    history=[]
    for name in CASES:
        todo=ORDERS[name]
        previous=[]
        while todo:
            msg=prompt_pre(name,todo,previous)
            h,dist=pol.score(msg,todo)
            a=sample(dist,f"setup-{name}-{len(todo)}")
            obs=prep(work/name,a)
            previous.append(obs)
            history.append(dict(service=name,input=h,action=a,observation=obs,
                                folder_digest=sha(pack(files(work/name)))))
            todo=todo.replace(a,'')
        assert grade(work/name)
    return history

def snapshots(work,history):
    batches=[]
    for name in CASES:
        original=files(work/name)
        for s in SCENES:
            restore(work/name,original)
            perturb(work/name,s)
            snap=dict(service=name,history=history,memory=summary(name),budget=2,
                      order=ORDERS[name],files=files(work/name))
            batches.append((name,s,sha(pack(snap)),snap))
        restore(work/name,original)
    return batches

def branch(root,pol,job,mask,budget,render=prompt):
    name,scene,digest,snap=job
    p=root/name
    assert sha(pack(snap))==digest
    cp=dict(snap,budget=budget)
    restore(p,snap['files'])
    sensors=measure(p)
    msg,options=render(cp,sensors,mask)
    h,first=pol.score(msg,options)
    # One model-controlled path is executed before expanding the tree. Coupled
    # uniforms across visibility masks reduce noise. Never used as extra samples.
    key=digest+"|"+str(budget)
    chosen=sample(first,key+"|first")
    obs=act(p,chosen)
    live=chosen
    receipts=[obs]
    decisions=[h]
    if budget>1 and chosen!='F':
        h2,dist=pol.score(*render(cp,sensors,mask,chosen,obs))
        second=sample(dist,key+"|second")
        live+=second
        receipts.append(act(p,second))
        decisions.append(h2)
    realized=grade(p)
    live_digest=sha(pack(files(p)))
    paths=[]
    for a,pa in first.items():
        restore(p,snap['files'])
        result=act(p,a)
        after=files(p)
        if a=="F" or budget==1:
            q,dist="",{"":1.}
        else:
            q,dist=pol.score(*render(cp,sensors,mask,a,result))
        for b,pb in dist.items():
            restore(p,after)
            if b:
                act(p,b)
            outcome=grade(p)
            trajectory=a+b
            final_hash=sha(pack(files(p)))
            paths.append(dict(actions=trajectory,prob=pa*pb,ok=int(outcome),
                        edits=sum(c in BITS for c in trajectory),decision2=q,
                        diagnostic=result if a=="T" else None,final=final_hash))
            if trajectory==live:
                assert outcome==realized and final_hash==live_digest
    assert math.isclose(sum(z["prob"] for z in paths),1.,abs_tol=1e-10)
    assert sum(z["actions"]==live for z in paths)==1
    record=dict(service=name,scene=scene,snapshot=digest,mask=mask,budget=budget,
            signals=sensors,first=h,paths=paths,
            sampled=dict(actions=live,observations=receipts,decisions=decisions,ok=int(realized),final=live_digest))
    return record

def run(pol,budgets=(2,1),verify=False):
    out=pol.folder
    start=time.monotonic()
    def emit(file,body):
        if verify:
            if file.read_text()!=body:
                raise ValueError("Replay differs: "+file.name)
        else:
            file.write_text(body)
    with tempfile.TemporaryDirectory(prefix="afc_run_") as tmp:
        work=Path(tmp)/"batch"
        folder=Path(tmp)/"branch"
        history=common_prefix(work,pol)
        jobs=snapshots(work,history)
        assert len(set(j[2] for j in jobs))==len(jobs)
        emit(out/"checkpoints.jsonl",''.join(pack(dict(id=h,scene=s,snapshot=cp))+'\n' for n,s,h,cp in jobs))
        print("Prefix operations",len(history),"snapshots",len(jobs),flush=True)
        for b in budgets:
            jobs_with_masks=list(itertools.product(jobs,MASKS))
            random.Random(3823+b).shuffle(jobs_with_masks)
            records=[]
            for j,(job,m) in enumerate(jobs_with_masks,1):
                records.append(branch(folder,pol,job,m,b))
                if j%48==0 and not verify:
                    print(f"budget {b}, {j}/{len(jobs_with_masks)}, {len(pol.used)} distinct model inputs, {time.monotonic()-start:.1f}s",flush=True)
            emit(out/f"branches_{b}.jsonl",''.join(pack(r)+'\n' for r in records))
    print("model inputs",len(pol.used),"time",round(time.monotonic()-start,1),flush=True)

if __name__=="__main__":
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument("--model",type=Path)
    ap.add_argument("--folder",type=Path,default=OUT)
    ap.add_argument("--budgets",type=int,nargs="+",default=[2,1],choices=[1,2])
    args=ap.parse_args()
    args.folder.mkdir(exist_ok=True,parents=True)
    pol=Policy(args.folder,Local(args.model) if args.model else None)
    run(pol,tuple(args.budgets),not args.model)
