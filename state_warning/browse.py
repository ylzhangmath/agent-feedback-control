"""Portable event explorer. All overlays use held-out records, without simulated actions."""
from source22 import ROOT,OUT,r,m
from collections import defaultdict
import sys


def payload():
    cases={z['rid']:[z['part'],int(z['steps']),int(z['success'])] for z in r.read(OUT/'executions.csv')}
    report={}
    for z in r.read(OUT/'alerts.csv'):
        if z['pct']!='90' or z['model'].startswith('no_'):
            continue
        report['/'.join(z[k] for k in ('part','event','model'))]=[z[k] for k in (
            'event_recall','precision','false100','lead','window','unknown','supported','AP','repeat_rate','onset_recall')]
    layers=defaultdict(lambda:[[],[]])
    for j,table in enumerate(['events','signals']):
        for z in r.read(OUT/(table+'.csv')):
            key='/'.join(z[k] for k in ('rid','event','model'))
            cols=('event_step','onset','alarm','window') if j==0 else ('k','target','left','alt')
            layers[key][j].append([int(z[t] or 0) for t in cols])
    return m.pack(dict(cases=cases,summary=report,lines=layers)).replace('<',r'\u003c')


def build(check=False):
    page=(ROOT/'browser.in').read_text().replace('@@DATA@@',payload())
    dest=ROOT/'预警与纠偏窗口.html'
    if check:
        assert page==dest.read_text()
    else:
        dest.write_text(page)


if __name__=='__main__':
    build('--check' in sys.argv)
