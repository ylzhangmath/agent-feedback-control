"""Build the portable report from the archived result tables."""
import csv
from html.parser import HTMLParser
import subprocess
import sys
from urllib.parse import unquote
from shared import OUT, ROOT, dump

DOC='第十六轮实验报告'
TITLE='一步之后，交付和知识各改变了什么？'
NAMES={'all':'全部工具步','20+':'至少 20 步','bfcl':'多轮工具','research':'信息研究',
       'tau2_airline':'航空','tau2_retail':'零售','tau2_telecom':'电信'}


def records(name):
    with (OUT/(name+'.csv')).open() as f:
        for r in csv.DictReader(f):
            yield '/'.join([r['level'],r['split'],r['subset']]),r


def panel():
    data={}
    for key,r in records('performance'):
        s=data.setdefault(key,dict(n=int(r['n']),u=int(r['unlabeled']),v={},c=[]))
        s['v'][r['method']]=float(r['score']) if r['score'] else None
    for key,r in records('classes'):
        if r['method']=='YK':
            data[key]['c'].append([r['label'],*[int(r[k]) for k in ('hit','actual','emit','unverified')],
                                    float(r['precision']) if r['precision'] else None])
    for key,r in records('intervals'):
        if r['left']=='YK' and r['right']=='old':
            data[key]['gap']=[float(r[k]) for k in ('diff','low','high')]
    assert len(data)==4*len(NAMES)
    for s in data.values():
        assert sum(c[2] for c in s['c'])==s['n']
        assert sum(c[3] for c in s['c'])==s['n']+s['u']
        assert sum(c[4] for c in s['c'])==s['u']
    opts=''.join(f'<option value="{k}">{v}</option>' for k,v in NAMES.items())
    return (ROOT/'panel.in').read_text().replace('@@DATA@@',dump(data)).replace('@@OPTIONS@@',opts)


class Check(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=set()
        self.refs=[]

    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if 'id' in a:
            assert a['id'] not in self.ids
            self.ids.add(a['id'])
        if tag=='a':
            self.refs.append(unquote(a['href']))


def build():
    md=(ROOT/(DOC+'.md')).read_text()
    html=subprocess.run(['pandoc','-s','-f','markdown-smart','--toc','--toc-depth=2','--section-divs',
        '--template=../state_trajectory/report.html5','-M','title='+TITLE],input=md,
        cwd=ROOT,capture_output=True,text=True,check=True).stdout
    header=f"""<header><small>反馈控制子系统　 /　 第十六轮　 /　 状态度量</small>
<h1>{TITLE}</h1>
<p>新写入的组件还没有通过整体验收，算不算进展？一条重复的查询，能否带来有用信息？</p>
<a href="#compare">比较五类工具任务</a>　·　<a href="README.md">复算与数据</a>　·　<a href="results/performance.csv">结果表</a></header>"""
    html=html.split('<header>')[0]+header+html.split('</header>')[1]
    html=html.replace('第七轮　/　目录','第十六轮　/　目录')
    style,body=panel().split('</style>')
    style=style.split('<style>')[1]
    extra="""article a{overflow-wrap:anywhere}article table{display:block;overflow-x:auto}
article td:first-child{min-width:6em}td:not(:first-child),th{min-width:5em}
@media print{article table{display:table}article td:first-child,td:not(:first-child),th{min-width:0}}"""
    assert html.count('<!-- PANEL -->')==1
    html=html.replace('</style>',extra+style+'</style>').replace('<!-- PANEL -->',body)
    html='\n'.join(s.rstrip() for s in html.splitlines())+'\n'
    check=Check()
    check.feed(html)
    for url in check.refs:
        if url.startswith('#'):
            assert url[1:] in check.ids,url
        elif not url.startswith('https://'):
            assert (ROOT/url).is_file(),url
    assert '@@' not in html
    target=ROOT/(DOC+'.html')
    if '--check' in sys.argv:
        assert html==target.read_text()
    else:
        target.write_text(html)
    print('Checked',len(check.refs),'links and anchors')


if __name__=='__main__':
    build()
