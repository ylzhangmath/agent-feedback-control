"""Public tables projected into one local HTML. No live outcome queries."""
from roots25 import *


def build(out=ROOT):
    def readset(name):
        return list(r.read(OUT/(name+'.csv')))
    values={v['root']:dict(x=v,pred={}) for v in readset('prefix')}
    for k in ['bounds','estimates']:
        for v in readset(k):
            values[v['root']][k]=v
    for v in readset('oof'):
        if v['model'] in ('simple','room','full'):
            values[v['root']]['pred'][v['scheme']+v['model']]=v
    rows=[z for z in readset('policies') if z['model'] in
             ('continue','write','wait','slack_rule','risk_rule','simple','room','full')]
    data=dict(index=values,rows=rows)
    html=(ROOT/'value.in').read_text().replace('@@DATA@@',m.pack(data).replace('<','\\u003c'))
    (out/'同点干预价值与可识别性.html').write_text(html)


if __name__=='__main__':
    build()
