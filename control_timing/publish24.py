"""Bundle paired records and independently scored trajectories into a local, read-only viewer."""
from arena24 import *


def render(out=ROOT):
    data={z['key']:dict(**z,arms={},edits={}) for z in r.compressed(OUT/'trace.jsonl.gz')}
    for v in r.read(OUT/'policies.csv'):
        data[v['key']]['arms'][v['mode']]={k:v[k] for k in
              ('path','changed','t','reads','scores','monitor','steps','fraction','success')}
    for v in r.read(OUT/'branches.csv'):
        data[v['key']]['edits'][v['path']]={k:v[k] for k in
              ('before','after','risk','slack','signal','prior','t','proposal')}
    payload=m.pack(data).replace('<','\\u003c')
    html=(ROOT/'panel.in').read_text().replace('@@RECORDS@@',payload)
    (out/'同点干预与终局收益.html').write_text(html)


if __name__=='__main__':
    render()
