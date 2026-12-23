"""Standalone UTF-8 report. The panel contains scored groups only."""
import runpy
import subprocess
import sys
from source21 import ROOT,REPO,OUT,m,r
sys.path.insert(0,str(REPO/'state_dual'))
Check=runpy.run_path(str(REPO/'state_dual/publish.py'))['Check']
sys.path.pop(0)
DOC='第二十一轮实验报告'


def payload():
    data={}
    def key(z):
        return '/'.join(z[k] for k in ['part','mode','view','target'])
    for z in r.read(OUT/'gate.csv'):
        if z['view'].startswith('stress'):
            continue
        block=data.setdefault(key(z),dict(policy={},methods={}))
        fields='n accepted structural unseen fallback unsupported uncertain accepted_ece unknown_ece bad stat_only stat_ece'.split()
        block['policy'][str(round(100*float(z['tolerance'])))]=[None if not z[f] else float(z[f]) for f in fields]
    for z in r.read(OUT/'risk.csv'):
        if key(z) in data:
            data[key(z)]['methods'][z['model']]=[float(z[f]) for f in ['forecast','observed','ece','brier','support']]
    assert all(len(u['policy'])==3 and len(u['methods'])>=5 for u in data.values())
    return m.pack(data).replace('<',r'\u003c')


def build(check=False):
    title='什么时候可以参考 Agent 的成功概率？'
    page=subprocess.run(['pandoc','-s','-f','markdown-smart','--toc','--toc-depth=2','--section-divs',
      '--template=../state_trajectory/report.html5','-M','title='+title],cwd=ROOT,
      input=(ROOT/(DOC+'.md')).read_text(),capture_output=True,text=True,check=True).stdout
    header=f"""<header><small>反馈控制子系统　/　阶段二　/　第二十一轮</small>
<h1>{title}</h1>
<p>在同一决策时点比较不同校准方法，并查看有多少次读数应该保留 Unknown。</p>
<a href="#explore">对照校准与覆盖</a>　·　<a href="README.md">数据与复算</a>　·　<a href="PROTOCOL.md">采集前方案</a></header>"""
    page=page.split('<header>')[0]+header+page.split('</header>')[1]
    style,body=(ROOT/'panel.in').read_text().replace('@@DATA@@',payload()).split('</style>')
    page=page.replace('第七轮　/　目录','第二十一轮　/　目录').replace('</style>',style.split('<style>')[1]+'</style>')
    page=page.replace('<!-- EXPLORE -->',body)
    page='\n'.join(s.rstrip() for s in page.splitlines())+'\n'
    links=Check()
    links.feed(page)
    for link in links.refs:
        if link.startswith('#'):
            assert link[1:] in links.ids,link
        else:
            assert (ROOT/link).exists(),link
    assert '@@' not in page and 'explore' in links.ids
    path=ROOT/(DOC+'.html')
    if check:
        assert path.read_text()==page
    else:
        path.write_text(page)
    print('Links verified',len(links.refs))


if __name__=='__main__':
    build('--check' in sys.argv)
