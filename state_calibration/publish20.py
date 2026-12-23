"""Portable interactive report built solely from archived results."""
import runpy
import subprocess
import sys
from cohorts import ROOT,REPO,OUT,r,m
sys.path.insert(0,str(REPO/'state_dual'))
Check=runpy.run_path(str(REPO/'state_dual/publish.py'))['Check']
sys.path.pop(0)
DOC='第二十轮实验报告'


def payload():
    scores={}
    bins={}
    for z in r.read(OUT/'risk.csv'):
        if z['view']!='all' or z['target']=='trend' or z['model']=='raw':
            continue
        key='/'.join(z[i] for i in ['part','target','model'])
        scores[key]=[float(z[k]) for k in ('n','groups','brier','ece','observed','forecast','support')]
    for z in r.read(OUT/'bins.csv'):
        key='/'.join(z[i] for i in ['part','target','model'])
        if key in scores:
            bins.setdefault(key,[]).append([float(z[k]) for k in ('bin','count','weight','forecast','observed')])
    assert scores.keys()==bins.keys() and len(scores)==7*9*6
    cases={p:[] for p in 'ABCM'}
    for z in r.compressed(OUT/'forecasts.jsonl.gz'):
        p=z['part']
        if z['rid'].split('/')[1] in ('schema-200','software-r20-B-02','software-r20-C-01'):
            cases[p].append(z)
    assert all(cases.values()) and [x['k'] for x in cases['C']]==[x['k'] for x in cases['M']]
    return m.pack(dict(scores=scores,bins=bins,cases=cases)).replace('<',r'\u003c')


def build(check=False):
    title='进展、保持与回退能否一起预测？'
    page=subprocess.run(['pandoc','-s','-f','markdown-smart','--toc','--toc-depth=2','--section-divs',
        '--template=../state_trajectory/report.html5','-M','title='+title],cwd=ROOT,
        input=(ROOT/(DOC+'.md')).read_text(),capture_output=True,text=True,check=True).stdout
    header=f"""<header><small>反馈控制子系统　/　阶段二　/　第二十轮</small>
<h1>{title}</h1>
<p>116 条新执行与 17,508 条公开轨迹。检查同一组概率能否说清未来十步、预算内达标与终局交付。</p>
<a href="#calibration">查看校准曲线</a>　·　<a href="#case">逐步对照概率</a>　·　<a href="README.md">数据与复算</a></header>"""
    page=page.split('<header>')[0]+header+page.split('</header>')[1]
    style,body=(ROOT/'panel.in').read_text().replace('@@PAYLOAD@@',payload()).split('</style>')
    left,right=body.split('@@SPLIT@@')
    page=page.replace('第七轮　/　目录','第二十轮　/　目录').replace('</style>',style.split('<style>')[1]+'</style>')
    page=page.replace('<!-- CALIBRATION -->',left).replace('<!-- CASE -->',right)
    page='\n'.join(s.rstrip() for s in page.splitlines())+'\n'
    links=Check()
    links.feed(page)
    for url in links.refs:
        if url.startswith('#'):
            assert url[1:] in links.ids,url
        else:
            assert (ROOT/url).exists(),url
    assert '@@' not in page and {'calibration','case'}<=links.ids
    output=ROOT/(DOC+'.html')
    if check:
        assert output.read_text()==page
    else:
        output.write_text(page)
    print('Checked links and anchors',len(links.refs))


if __name__=='__main__':
    build('--check' in sys.argv)
