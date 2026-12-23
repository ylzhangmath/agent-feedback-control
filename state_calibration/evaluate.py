"""Run locked comparisons, without collecting or sending actions."""
from collections import defaultdict
from time import monotonic
from cohorts import OUT,PARTS,r,live
import events
from assess import assess


def run(dst=OUT,parts=PARTS):
    r.OUT=dst
    store=defaultdict(list)
    points=[]
    clusters=[]
    pack=events.archive() if any(p in 'ABCM' for p in parts) else (None,None,None)
    for p in parts:
        t=monotonic()
        d=events.Dataset(p,events.items(p,*pack))
        print(p,'rows',len(d.code),'loaded',round(monotonic()-t,2),flush=True)
        result,jobs,pts=assess(d)
        for name,rows in result.items():
            store[name].extend(rows)
        clusters.extend(jobs)
        points.extend(pts)
        del d
        print(p,'complete',round(monotonic()-t,2),flush=True)
    for key,rows in store.items():
        r.table(key,rows)
    r.save(dst/'task_risks.jsonl.gz',clusters)
    if points:
        r.save(dst/'forecasts.jsonl.gz',points)
    if pack[2]:
        rows=[]
        for p,runs in pack[2].items():
            for part,domain,rid,cap,g,needs,q,batch,_ in runs:
                hits=[i for i,(_,passed) in enumerate(batch,1) if len(passed)==len(needs)]
                rows.append(dict(part=p,domain=domain,rid=rid,limit=cap,steps=len(batch),
                             first=hits[0] if hits else '',final=int(len(batch) in hits)))
        r.table('heldout',rows)


if __name__=='__main__':
    run()
