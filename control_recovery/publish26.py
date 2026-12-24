"""Portable local viewer. No live model or remote assets needed."""
from branch26 import *

FILE='改完这一步还做得完吗.html'


def build(folder=BASE,source=OUT):
    def rows(name):
        return list(r.read(source/(name+'.csv')))
    roots={z['root']:dict(p=z,models={},streams={}) for z in rows('prefix')}
    for k in ['roots','offline']:
        for z in rows(k):
            roots[z['root']][k]=z
    for z in rows('predictions'):
        if z['scheme']=='fold' and z['model'] in ('simple','room','joint','action'):
            roots[z['root']]['models'][z['model']]=z
    for v in r.compressed(DATA/'branches.jsonl.gz'):
        x=roots[v['root']]['streams']
        if v['arm'] not in x:
            x[v['arm']]=[]
        assert v['rep']==len(x[v['arm']])
        x[v['arm']].append([v['ok'],v['delay'],v['reads'],v['step'],v['need'],v['reason']])
    content=dict(roots=roots,accounting=rows('accounting'),
        policies=[v for v in rows('policies') if v['scheme']=='fold'],
        effects=[v for v in rows('effects') if v['scheme']=='fold' and v['subset']=='all'])
    template=(BASE/'view.in').read_text()
    (folder/FILE).write_text(template.replace('@@DATA@@',m.pack(content).replace('<','\\u003c')))


if __name__=='__main__':
    build()
