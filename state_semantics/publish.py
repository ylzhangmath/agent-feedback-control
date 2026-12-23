"""Generate and check the standalone article with its evidence views."""
import csv
import json
import subprocess
import sys
from html.parser import HTMLParser
from urllib.parse import unquote
from base import BASE, OUT, read, compact

DOC = '第十五轮实验报告'
TITLE = '从自然语言目标到可核验的进展'
GROUPS = dict(all='全部', research='信息研究', bfcl='多轮工具', tau2_airline='航空', tau2_retail='零售',
              tau2_telecom='电信')
GROUPS['20+'] = '至少 20 步'
METHODS = dict(joint='当步、目标和历史', history='当步和历史', goal='当步和目标',
               current='当步', repeat='重复规则', receipt='返回规则')


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.refs = set(), []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if 'id' in a:
            assert a['id'] not in self.ids
            self.ids.add(a['id'])
        if tag == 'a':
            self.refs.append(unquote(a['href']))


def opts(values):
    return ''.join(f'<option value="{k}">{v}</option>' for k,v in values.items())


def build():
    stats = {k:{m:{} for m in METHODS} for k in GROUPS}
    with (OUT/'m3_steps.csv').open() as f:
        for r in csv.DictReader(f):
            stats[r['slice']][r['method']][r['split']] = {
                k:float(r[k]) for k in ('macro','n','neutral_recall','t1p0','t1p1','t1p2')}
    assert all(set(v)=={'fold','group'} for a in stats.values() for v in a.values())
    example = next(r for r in read('objects') if r['rid']=='bbcf6a9dd56da017')
    replay = {k:example[k] for k in ['slots','codes']}
    assert [replay['slots'][i-1] for i in [26,30,33,35]]==['1','0','1','0']
    panel = (BASE/'panel.in').read_text().replace('@@DOMAIN@@',opts(GROUPS)).replace(
        '@@METHOD@@',opts(METHODS)).replace('@@STATS@@',compact(stats)).replace('@@REPLAY@@',compact(replay))
    trace = f"""<div class="study" id="timeline">
<h3>同一件物品放入两次，当前有几件</h3>
<small>双物放置　·　可拖动查看全部 {example['n']} 步，或跳到四个变化点</small>
<input type="range" id="step" aria-label="回放步骤" min="1" max="{example['n']}" value="33">
<div class="ctrl">""" + ''.join(f'<button data-jump="{i}">第 {i} 步</button>' for i in [26,30,33,35])+"""
</div><div class="box"><output id="state" aria-live="polite"></output><span id="detail"></span></div></div>"""
    md = (BASE/(DOC+'.md')).read_text()
    assert md.count('# M3　准备、探索与推进') == 1
    md = md.replace('# M3　准备、探索与推进', '<!-- TRACE -->\n\n# M3　准备、探索与推进')
    html = subprocess.run(['pandoc','-s','-f','markdown-smart','--toc','--toc-depth=2','--section-divs',
        '--template=../state_trajectory/report.html5','-M','title='+TITLE],
        cwd=BASE, input=md, capture_output=True,text=True,check=True).stdout
    header = f"""<header><small>反馈控制子系统　 /　 第十五轮　 /　 状态度量</small>
<h1>{TITLE}</h1>
<p>一次请求里有几项必须兑现的结果？一次探索改变了交付物、增加了可用信息，还是只留下了动作记录？</p>
<a href="#timeline">回放物品放置</a>　·　<a href="#transfer">比较跨任务表现</a>　·　<a href="README.md">数据与复现</a></header>"""
    html = html.split('<header>')[0]+header+html.split('</header>')[1]
    html = html.replace('第七轮　/　目录','第十五轮　/　目录')
    css = """article table{display:block;overflow-x:auto}article td:first-child{min-width:6em}
td:not(:first-child),th{min-width:5em}article a{overflow-wrap:anywhere}
@media print{article table{display:table}article td:first-child,td:not(:first-child),th{min-width:0}}"""
    css += panel.split('<style>')[1].split('</style>')[0]
    html = html.replace('</style>',css+'</style>').replace('<!-- TRACE -->',trace)
    html = html.replace('<!-- PANEL -->',panel.split('</style>')[1])
    html = '\n'.join(s.rstrip() for s in html.splitlines())+'\n'
    check = Links()
    check.feed(html)
    for url in check.refs:
        if url.startswith('#'):
            assert url[1:] in check.ids, url
        elif not url.startswith('https://'):
            assert (BASE/url).is_file(), url
    dest = BASE/(DOC+'.html')
    if '--check' in sys.argv:
        assert dest.read_text()==html
    else:
        dest.write_text(html)
    print('verified',len(check.refs),'anchors or links')


if __name__ == '__main__':
    build()
