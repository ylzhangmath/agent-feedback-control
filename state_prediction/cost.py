"""Incremental memory payload and cost for history materialization after the readout."""
from time import perf_counter_ns
from collections import defaultdict,deque
from statistics import median
import numpy as np
from live import OUT,r,m
from streams import replay,controlled,public_iter
from design import memory,history_row


def cases(p):
    if p in 'ABC' or p=='M':
        for run in replay('C' if p=='M' else p):
            frames,_=controlled(run,p=='M')
            yield from ((run[2],j,frames,j) for j in range(len(frames)))
    else:
        for h,_,frames,i,_ in public_iter(p):
            yield h['rid'],i,frames,i


def benchmark():
    store=[]
    for p in 'ABCMOSX':
        obs=defaultdict(list)
        prev=None
        for rid,k,frames,i in cases(p):
            if prev!=rid:
                prev=rid
                start=0
                past=deque(maxlen=10)
            for z in frames[start:i]:
                past.append(history_row(z))
            start=i
            # Select by ordinal, not by outcome or ultimate length.
            if len(past)!=10 or len(obs['summary_us'])>=1000:
                continue
            rows=list(past)
            a=perf_counter_ns()
            summary=memory(rows,10)
            b=perf_counter_ns()
            bit=history_row(frames[i])
            c=perf_counter_ns()
            obs['summary_us'].append((b-a)/1000)
            obs['row_us'].append((c-b)/1000)
            obs['three_json'].append(len(m.pack([x[:3] for x in rows[-3:]]).encode()))
            obs['ten_json'].append(len(m.pack([x[:3] for x in rows]).encode()))
            obs['order_float32'].append(10*len(bit[3])*4)
            obs['summary_float32'].append(sum(map(len,summary.values()))*4)
        for name,x in obs.items():
            store.append(dict(part=p,measure=name,n=len(x),median=median(x),
                            p95=round(float(np.percentile(x,95)),4)))
    r.OUT=OUT
    r.table('cost',store)


if __name__=='__main__':
    benchmark()
