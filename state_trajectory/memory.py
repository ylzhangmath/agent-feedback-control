"""Incremental older context vs replacement, plus isolated computation on already coded events."""
from followup import *
from features import history,update
import time,statistics,platform
def latest(group):
    d=load(group)
    main=dict(np.load(OUT/(group+'_task_y.npz')))
    parts={'s':np.column_stack([d['B'],d['C'],d['V'],onehot(d['_kind']),onehot(d['_agent'])]),
           'l':np.column_stack([d[k] for k in GR]),'h':d['H'],'m':d['M']}
    pred=customcv(d,parts,{'LH':['s','l','h'],'LM':['s','l','m']})
    np.savez_compressed(OUT/(group+'_older.npz'),**pred)
    pred[FULL]=main[FULL]
    rows=compare(d,pred,[(FULL,'LH'),(FULL,'LM')])
    write(OUT/(group+'_older.csv'),rows)
    print(group,rows[:2])
def bench(group):
    rows=[]
    for src in (FILES if group=='public' else [group]):
        runs=[]
        for row in stream(src):
            runs.append(row['events'])
            if len(runs)>=100:break
        num=sum(map(len,runs))
        def one():
            z=0
            for run in runs:
                prev=None;q=0.
                for event in run:
                    s=event[4]
                    if prev is not None:q=.8*q+.2*int(s>prev)
                    prev=s
                z+=q
            return z
        def six():
            z=0
            for run in runs:
                m=None
                for e in run:m=update(m,e)
                z+=m[-1][0]
            return z
        def ten():
            z=0
            for run in runs:
                tail=[]
                for e in run:
                    tail.append(e)
                    if len(tail)>10:tail.pop(0)
                    z+=history(tail)[0][0]
            return z
        assert abs(one()-six())<1.e-8
        for f in (one,six,ten):
            f()
            times=[]
            for _ in range(7):
                t=time.process_time_ns();f()
                times.append((time.process_time_ns()-t)/1000/num)
            rows.append(dict(source=src,runs=len(runs),events=num,method=f.__name__,cpu_us_per_event=statistics.median(times),
                             python=platform.python_version(),arch=platform.machine()))
    write(OUT/(group+'_timing.csv'),rows)
if __name__=='__main__':
    for group in sys.argv[1:]:latest(group);bench(group)

