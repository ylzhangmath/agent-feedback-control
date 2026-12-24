"""Auditable, presentation-only rounding. No model selection."""
import sys
from source22 import ROOT,OUT,r

EVENTS=dict(stall='停滞确认',loop='循环确认',drift='重复旧写',plan='计划失效',regress='成果回退',
            errors='失配累积',budget='静态预算越界',failure='终局失败')
MODELS=['rule','simple','now','history','trend','joint']


def val(z,name):
    if z[name]=='':
        return '—'
    x=float(z[name])
    if name in ('lead','left','onset_lead','earliest'):
        return f'{x:g}'
    if name in ('false100','AP','brier'):
        return f'{x:.3f}'
    return f'{x*100:.1f}'


def build():
    rows=list(r.read(OUT/'alerts.csv'))
    regular={(z['part'],z['event'],z['model']):z for z in rows if z['pct']=='90'}
    seq=[(p,e) for p,e,j in regular if j=='joint']
    lines=['# 第二十二轮分域读数','',
       '除计数、步数、每百步误报、AP 和 Brier 外，表中均为百分数。横线表示没有分母或证据。grade 的局部或强标准按未舍入值判定。所有命中均相对确认步，每个事件只按首次报警计提前量。','',
       '## 主联合读出，固定第 90 分位','',
       '|组|事件|事件数|报警|精确率|点召回|F1|AP|事件召回|漏报|误报/百步|重复率|Unknown|',
       '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    def line(p,e,values):
        lines.append('|'+ '|'.join([p,EVENTS[e],*values])+'|')
    for p,e in seq:
        z=regular[p,e,'joint']
        line(p,e,[z['events'],z['alerts']]+[val(z,k) for k in
             'precision recall f1 AP event_recall miss false100 repeat_rate unknown'.split()])
    lines+=['','## 首次报警与机会','',
     '提前列为中位数和最大步数，余额为全部报警的中位数。可行、另选、时间的分母是首次命中。有效召回的分母为全部事件，只计符合可行代理的首次命中。负起点提前量表示确认前已经开始。','',
     '|组|事件|命中|提前|最大|起点提前|起点召回|余额|仅时间条件|可行|另选|有效召回|主标准|',
     '|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|']
    for p,e in seq:
        z=regular[p,e,'joint']
        line(p,e,[z['hits']]+[val(z,k) for k in
            'lead earliest onset_lead onset_recall left time_only window alternate effective_recall'.split()]
            +[dict(strong='强',local='局部',insufficient='未过')[z['grade']]])
    lines+=['','## 同点方法对照','',
        '每格为事件召回百分数 / 每百步误报次数。基线为进度加预算。排序及配对细节见[原始表](results/alerts.csv)与[删项](results/effects.csv)。','',
        '|组|事件|规则|基线|当前|加历史|趋势|联合|','|---|---|---:|---:|---:|---:|---:|---:|']
    for p,e in seq:
        line(p,e,[val(regular[p,e,j],'event_recall')+' / '+val(regular[p,e,j],'false100') for j in MODELS])
    path=ROOT/'第二十二轮结果表.md'
    body='\n'.join(lines)+'\n'
    if '--check' in sys.argv:
        assert path.read_text()==body
    else:
        path.write_text(body)

if __name__=='__main__':
    build()
