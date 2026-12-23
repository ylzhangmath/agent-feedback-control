
"""Descriptive timing, no IO, no external measurement retrieval. Keep machine runs separate."""
from time import perf_counter_ns as tick
import platform
from math import ceil
import runs as r
from runs import m
import missing


def stats(rows,keys,units):
    for tags,rs in r.groups(rows,*keys):
        for name,unit in units.items():
            xs=sorted(x[name] for x in rs)
            yield dict(**tags,measure=name,unit=unit,n=len(xs),
                p50=xs[ceil(.5*len(xs))-1],p95=xs[ceil(.95*len(xs))-1],maximum=xs[-1])


def measure():
    costs=[]
    fields=[]
    for part,_,rid,cap,g,needs,permit,batch in r.runs():
        s=m.initial(g,needs,cap,permit)
        for e,_,_ in batch:
            a=tick()
            z=m.apply(s,e)
            b=tick()
            m.diagnose(s,e,z)
            c=tick()
            raw=m.pack(s).encode()
            d=tick()
            costs.append(dict(part=part,base=(b-a)/1000,diagnose=(c-b)/1000,encode=(d-c)/1000,
               update=(c-a)/1000,with_encoding=(d-a)/1000,state=len(raw),event=len(m.pack(e).encode())))
            for name in m.FIELDS:
                fields.append(dict(part=part,field=name,payload=len(m.pack(z[name]).encode())))
    delayed=[]
    for _ in missing.eval_c({(x['rid'],x['k']):x for x in r.all_rows() if x['part']=='C'},delayed):
        pass
    out=r.OUT
    r.OUT=r.ROOT/'cost'
    r.table('timing',stats(costs,['part'],dict(base='us',diagnose='us',update='us',encode='us',
                                      with_encoding='us',state='bytes',event='bytes')))
    r.table('fields',stats(fields,['part','field'],dict(payload='bytes')))
    r.table('inference',stats([dict(profile=p,elapsed=t,worlds=w,input_size=i)
        for p,t,w,i in delayed],['profile'],dict(elapsed='us',worlds='count',input_size='bytes')))
    r.OUT=out
    print(platform.system(),platform.machine(),platform.python_version())


if __name__=='__main__':
    measure()
