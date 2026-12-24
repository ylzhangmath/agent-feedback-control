"""Render a self-contained comparison from archived observations and branch outcomes."""
from run27 import *
from collections import defaultdict

FILE='等待成本与最后纠偏窗口.html'


def build(dest=HERE,source=OUT):
    def rows(k):
        return list(r.read(source/(k+'.csv')))
    points={v['root']:dict(**v,streams=[]) for v in rows('roots')}
    for z in rows('streams'):
        points[z['root']]['streams'].append(z)
    data=dict(points=points,tasks=rows('tasks'),final=rows('boundary'),
              prices=rows('prices'),rates=rows('policies'),comparisons=rows('contrasts'))
    raw=(HERE/'wait.in').read_text().replace('@@DATA@@',m.pack(data).replace('<','\\u003c'))
    (dest/FILE).write_text(raw)


if __name__=='__main__':
    build()
