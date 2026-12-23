"""Build the review offline. The catalogue CSV and evidence tables are authoritative."""
import csv
from collections import Counter
from html import escape
from html.parser import HTMLParser
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent
TITLE = 'Agent 长程任务状态度量候选指标池 v1.0'
NAME = '候选指标池'
TASKS = '软件 研究 写作 分析 规划 协作'.split()
TIMES = {'在线': 36, '伴随': 2, '预测': 2, '影子': 1, '离线': 4}


def read(name):
    return (ROOT / name).read_text(encoding='utf-8')


def table(name):
    with (ROOT / (name + '.csv')).open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        entries = list(reader)
        key = reader.fieldnames[0]
    for row in entries:
        assert None not in row and all(v and v == v.strip() for v in row.values()), row
    rows = {row[key]: row for row in entries}
    assert len(entries) == len(rows), name
    return rows


def ids(prefix, count):
    return [f'{prefix}{i:02d}' for i in range(1, count + 1)]


def validate(pool, sources, history):
    old = table('../候选指标字典')
    assert list(pool) == list(old) + ids('T', 23) + ids('D', 14)
    assert all(pool[key]['名称'] == row['名称'] for key, row in old.items())
    assert list(history) == ids('H', 13)
    assert list(sources) == sum((ids(k, n) for k, n in zip('CPFARQ', [6, 6, 6, 13, 6, 2])), [])
    assert len({r['链接'] for r in sources.values()}) == 39
    assert Counter(r['时点'] for r in pool.values()) == TIMES
    assert Counter(r['依据等级'] for r in pool.values()) == dict.fromkeys(['局部实测', '相关反例', '迁移提案'], 15)
    seen_methods, seen_rounds = set(), set()
    for key, row in pool.items():
        assert row['归类'] == {'T': '任务特定', 'D': '异常诊断'}.get(key[0], '通用核心')
        assert row['增量成本'] in ['高', '中', '低']
        assert row['适用任务'] == '通用' or set(row['适用任务'].split()) <= set(TASKS)
        refs = set(row['外部方法'].split())
        rounds = set(row['项目参照'].split()) - {'—'}
        assert refs and refs <= sources.keys() and rounds <= history.keys()
        assert rounds or row['依据等级'] == '迁移提案'
        seen_methods.update(refs)
        seen_rounds.update(rounds)
    assert seen_methods == sources.keys() - {'Q01', 'Q02'} and seen_rounds == history.keys()
    md = read(NAME + '.md')
    for s in sources.values():
        assert s['链接'].startswith('https://') and s['链接'] in md, s
    for h in history.values():
        assert (ROOT / h['原报告']).is_file() and h['原报告'] in md
    return md


def link(path, label):
    return f'<a href="{escape(path)}">{escape(label)}</a>'


def select(name, label, choices):
    options = '<option value="">全部</option>' + ''.join(
        f'<option>{escape(choice)}</option>' for choice in choices)
    return f'<label>{label}<select name="{name}">{options}</select></label>'


def panel(pool, sources, history):
    controls = ''.join([
        '<label>查找指标或来源<input type="search" name="q" placeholder="编号、现象、来源"></label>',
        select('tier', '归类', ['通用核心', '任务特定', '异常诊断']),
        select('task', '任务（含通用）', TASKS),
        select('time', '时点', TIMES),
        select('cost', '增量成本', ['低', '中', '高']),
        select('level', '项目依据', ['局部实测', '相关反例', '迁移提案']),
    ])
    cards = []
    for key, r in pool.items():
        attrs = {'tier': '归类', 'tasks': '适用任务', 'time': '时点', 'cost': '增量成本', 'level': '依据等级'}
        metadata = ' '.join(f'data-{k}="{escape(r[v])}"' for k, v in attrs.items())
        badges = ' · '.join([r['归类'], r['时点'], r['增量成本'] + '成本', r['依据等级']])
        fields = ['适用任务', '计算与输出', '最少输入', '启用与更新', '缺失处理与反例', '保留理由与验收重点']
        body = ''.join(f'<dt>{f}</dt><dd>{escape(r[f])}</dd>' for f in fields)
        refs = ''.join(link(sources[k]['链接'], k + ' ' + sources[k]['原文'])
                       for k in r['外部方法'].split())
        rounds = ''.join(link(history[k]['原报告'], k + ' ' + history[k]['设计与材料'])
                         for k in r['项目参照'].split() if k != '—')
        cards.append(f"""<details class="card" id="item-{key}" {metadata}>
<summary><b>{key}</b>{escape(r['名称'])}<span>{badges}</span></summary>
<dl>{body}<dt>外部方法</dt><dd>{refs}</dd>
<dt>项目参照</dt><dd>{rounds or '暂无直接对应轮次'}</dd></dl></details>""")
    return f"""<div id="pool">
<div id="tools">{controls}
<div class="status"><output aria-live="polite">显示 45 / 45 项</output>
<button id="toggle" type="button">展开所选</button><button id="clear" type="button">清除筛选</button></div></div>
<p id="empty" hidden>没有匹配项。可以清除筛选，或只输入一个关键词。</p>
<div id="catalog" role="region" aria-label="候选指标明细" tabindex="0">
{chr(10).join(cards)}</div></div>
<script>{read('catalog.js')}</script>"""


def rounds_panel(history):
    cards = []
    for key, r in history.items():
        cards.append(f"""<details class="card"><summary>{key}　{escape(r['设计与材料'])}</summary>
<p>{escape(r['原结论或反例'])}</p><p><strong>度量启发　</strong>{escape(r['对度量的启发'])}</p>
<p><strong>边界　</strong>{escape(r['边界'])}</p><p>{link(r['原报告'], '阅读原报告')}</p></details>""")
    return '<div id="evidence">\n' + '\n'.join(cards) + '</div>'


class Audit(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.anchors = [], set()

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if 'id' in data:
            assert data['id'] not in self.anchors, data['id']
            self.anchors.add(data['id'])
        if tag == 'a':
            self.links.append(unquote(data['href']))

    def check(self, sources):
        for value in self.links:
            if value.startswith('#'):
                assert value[1:] in self.anchors, value
            elif value.startswith('https://'):
                assert value in {unquote(s['链接']) for s in sources.values()}, value
            else:
                assert not value.startswith('/') and (ROOT / value).is_file(), value
        assert len([x for x in self.anchors if x.startswith('item-')]) == 45


def build(check=False):
    pool, sources, history = [table(n) for n in [NAME, '来源索引', '十三轮证据']]
    md = validate(pool, sources, history)
    html = subprocess.run(
        ['pandoc', '-s', '--from=markdown-smart', '--toc', '--toc-depth=1', '--section-divs',
         '--template=../../state_trajectory/report.html5', '-M', 'title=' + TITLE],
        cwd=ROOT, input=md, text=True, capture_output=True, check=True).stdout
    assert html.count('<header>') == html.count('</header>') == 1
    intro = f"""<header>
<small>反馈控制子系统　 /　 第一阶段　 /　 研究评审</small>
<h1>{TITLE}</h1>
<p>用六个问题描述当前任务，逐项附证据，逐检查点记录预算。按任务选用验收方法，在出现异常时追查原因。</p>
<a class="jump" href="#pool">筛选 45 项候选</a>
<a href="候选指标池.csv">下载字典</a>　·　<a href="#evidence">逐轮证据</a>　·　<a href="来源索引.csv">来源索引</a>
</header>"""
    html = html.split('<header>')[0] + intro + html.split('</header>')[1]
    html = html.replace('第七轮　/　目录', '候选指标池　/　目录').replace('</style>', read('catalog.css') + '</style>')
    for tag, content in [('METRICS', panel(pool, sources, history)), ('HISTORY', rounds_panel(history))]:
        marker = f'<!-- {tag} -->'
        assert html.count(marker) == 1
        html = html.replace(marker, content)
    html = html.replace('href="候选指标池.html"', 'href="#pool"')
    html = '\n'.join(line.rstrip() for line in html.splitlines()) + '\n'
    assert '结果速查.csv' not in html and '第 7 轮' not in html and 'href="undefined"' not in html
    path = ROOT / (NAME + '.html')
    audit = Audit()
    audit.feed(html)
    audit.check(sources)
    if check:
        assert path.read_text(encoding='utf-8') == html, '页面需重新生成'
    else:
        path.write_text(html, encoding='utf-8')
    print(f'通过　{len(pool)} 项候选　{len(sources)} 项来源　{len(history)} 轮　{len(audit.links)} 处链接结构与本地路径')


if __name__ == '__main__':
    build('--check' in sys.argv)
