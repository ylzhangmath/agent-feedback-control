"""Offline report and experiment explorer. No remote scripts."""
from summarize import *
import subprocess,tempfile
from html.parser import HTMLParser
from urllib.parse import unquote
MAIN='第十轮实验报告';EXPLORER='观测与反例'
def page():
    data={a['groups']:{k:int(a[k]) for k in ['blocks_bad',*DOM]} for a in read_table('sets') if a['query']=='DOR'}
    grid={q:{} for q in [*AXES,'DOR']}
    for r in read_table('sets'):
        if r['query'] in grid:grid[r['query']][r['groups']]=int(r['blocks_bad'])
    traces=defaultdict(list)
    for r in read_table('trace'):
        traces[r['key']].append([r[k] for k in ['step','subject','request','reason','action','unit','mode','target',
          'plan_mode','plan_lane','lane','n_pass','truth','proof+tail6','proof+tail12','active+proof?']])
    html=(ROOT/'explorer.in').read_text().replace('@@PAYLOAD@@',dump([grid,traces]))
    (ROOT/(EXPLORER+'.html')).write_text(html)
    template=(ROOT.parent/'state_trajectory/report.html5').read_text()
    template=template.replace('第七轮','第十轮').replace('第 7 轮　 /　 观察与预测','第 10 轮　 /　 随机需求与计划更新')
    a=template.index('<p>',template.index('</h1>'));b=template.index('</header>')
    template=template[:a]+'''<p>64 条模型执行与 256 组匹配检查点，分别检验当前能判什么、遗忘什么会犯错、最少需要如何更新。</p>
<a href="观测与反例.html">切换观测并回放轨迹</a>　·　<a href="PROTOCOL.md">运行前协议</a>　·　<a href="README.md">数据与复核</a>
'''+template[b:]
    template=template.replace('</style>','article table{display:block;overflow:auto} td{min-width:4em} td:first-child{min-width:6em} td:last-child{min-width:5em} @media print{article table{display:table;overflow:visible}td,th{min-width:0!important}}</style>')
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'report.html5';p.write_text(template)
        subprocess.run(['pandoc','--mathml','-s','--toc','--toc-depth=2','--section-divs','--template',str(p),
             '-M','title=怎样区分目标漂移、计划失效与合理重规划？',MAIN+'.md','-o',MAIN+'.html'],cwd=ROOT,check=True)
class Inspect(HTMLParser):
    def __init__(self):
        super().__init__();self.links=[];self.ids=set()
    def handle_starttag(self,tag,attrs):
        for k,v in attrs:
            if k=='id':assert v not in self.ids;self.ids.add(v)
            if k in ('href','src'):self.links.append(v)
def verify_pages():
    for file in [MAIN,EXPLORER]:
        src=(ROOT/(file+'.html')).read_text();parser=Inspect();parser.feed(src)
        assert '@@' not in src
        for link in parser.links:
            if link.startswith('#'):assert unquote(link[1:]) in parser.ids,link
            elif not link.startswith('https://'):assert (ROOT/unquote(link)).is_file(),link
        print(file,len(parser.links),'links')
if __name__=='__main__':page();verify_pages()
