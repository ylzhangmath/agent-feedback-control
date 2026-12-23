"""Standalone report creation, no network."""
import csv
import json
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent
FILE = '第十四轮实验报告'
TITLE = '四项状态读数在长程 Agent 任务中有多可靠'
GROUPS = dict(all='全部任务', A='单人静态', B='多版本协作', ledger='账目核对', schema='字段迁移',
              schedule='依赖排程', maintenance='版本维护', planning='协作排程', research='资料报告',
              software='程序修复')
GROUPS.update({'0': '预算早段', '1': '预算中段', '2': '预算晚段'})


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.urls = set(), []

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if 'id' in attr:
            assert attr['id'] not in self.ids
            self.ids.add(attr['id'])
        if tag == 'a':
            self.urls.append(unquote(attr['href']))


def build():
    with (ROOT/'results/missing.csv').open() as f:
        summary = {r['group']: {k:float(v) if k == 'width' else int(v)
                    for k, v in r.items() if k != 'group'} for r in csv.DictReader(f)}
    assert summary.keys() == GROUPS.keys()
    opts = ''.join(f'<option value="{k}">{v}</option>' for k, v in GROUPS.items())
    panel = (ROOT / 'panel.in').read_text().replace('@@CHOICES@@', opts).replace('@@DATA@@', json.dumps(summary))
    html = subprocess.check_output(['pandoc', '-s', '-f', 'markdown-smart', '--toc', '--toc-depth=2',
        '--template=../state_trajectory/report.html5', '--section-divs', '-M', 'title='+TITLE,
        FILE+'.md'], cwd=ROOT, text=True)
    header = f"""<header>
<small>反馈控制子系统　 /　 第十四轮　 /　 状态度量</small>
<h1>{TITLE}</h1>
<p>9,095 个结构化检查点、3,236 条公开交互轨迹、296 条软件修复记录。两种小模型分别盲评，并轮换选项复核。</p>
<a href="#explore">切换任务看缺失影响</a>　·　<a href="results/local.csv">下载分组结果</a>　·　<a href="README.md">复现说明</a>
</header>"""
    html = html.split('<header>')[0] + header + html.split('</header>')[1]
    html = html.replace('第七轮　/　目录', '第十四轮　/　目录')
    style = """article table{display:block;overflow:auto}article td:first-child{min-width:6em}
td:not(:first-child),th{min-width:5.5em}article a{overflow-wrap:anywhere}
@media print{article table{display:table}article td:first-child,td:not(:first-child),th{min-width:0}}"""
    assert html.count('<!-- INSPECT -->') == 1
    html = html.replace('</style>', style+'</style>').replace('<!-- INSPECT -->', panel)
    html = '\n'.join(line.rstrip() for line in html.splitlines())+'\n'
    check = Links()
    check.feed(html)
    for url in check.urls:
        if url.startswith('#'):
            assert url[1:] in check.ids, url
        elif not url.startswith('https://'):
            assert (ROOT/url).is_file(), url
    dest = ROOT/(FILE+'.html')
    if '--check' in sys.argv:
        assert dest.read_text() == html
    else:
        dest.write_text(html)
    print('report verified', len(check.urls), 'links', len(summary), 'slices')


if __name__ == '__main__':
    build()
