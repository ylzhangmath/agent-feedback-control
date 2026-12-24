"""Create deterministic experiment tables. Timing is stored separately."""
from collections import defaultdict
from readout import capture,r,OUT,ROOT,routes,packed
from effects24 import study
import numpy as np


def analyze(target=OUT,measure=False):
    tables=defaultdict(list)
    jobs,branches=capture()
    ticks=[]
    view,unique=routes(jobs,branches,tables,ticks if measure else None,True)
    study(tables)
    counts=[sum(len(v['events']) for v in vs) for vs in (jobs,branches)]
    tables['inventory'].append(dict(tasks=len(jobs),prefix_steps=counts[0],cuts=len(tables['checkpoints']),
                         forks=len(branches),suffix_steps=counts[1],new_prompts=unique-counts[0],
                         reused_proposals=sum(counts)-unique,logical_arms=len(tables['policies'])))
    print(tables['inventory'],flush=True)
    r.OUT=target
    for name,rows in tables.items():
        r.table(name,rows)
    r.save(target/'trace.jsonl.gz',view)
    if measure:
        r.OUT=ROOT
        x=np.array(ticks)
        r.table('timing',[packed(measure=name,n=len(z),p50_us=np.median(z),p95_us=np.quantile(z,.95))
                          for name,z in [('state_forecast',x[:,0]),('card_parser',x[:,1]),('total',x.sum(1))]])


if __name__=='__main__':
    analyze(measure=True)
