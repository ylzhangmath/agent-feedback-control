"""Build local reports and an offline viewer from the original per-event records."""
from world import *
from html import escape
from html.parser import HTMLParser
from urllib.parse import unquote
import subprocess
MAIN='第九轮实验报告'
GLOSS='形式化定义与指标字典'
VIS='执行轨迹'
def page(a):
    steps=[]
    for i,e in enumerate(a['events']):
        op,j,b=e['move']
        steps.append([dict(prepare='准备',write='写入',inspect='查询')[op],j,b,e['goal'][j],e['plan'][j],
          e['count'],len(e['passed']),e['align'],e['conform'],e['valid'],
          len(e['passed'])-len(e['before']),len(e['before'])-(len(a['events'][i-1]['passed']) if i else 0),
          ['新增','已有','保存'][['new','known','saved'].index(e['receipt'])],
          int(i>0 and a['events'][i-1]['plan']!=e['plan']),int(e['prepared'])])
    return dict(k=a['key'],n=a['limit'],s=steps)
def viewer():
    dataset=sorted(map(page,loadlines(DATA/'agent.jsonl')),key=lambda a:a['k'])
    assert len(dataset)==48 and sum(len(a['s']) for a in dataset)==1045
    template=(ROOT/'viewer.html.in').read_text()
    (ROOT/(VIS+'.html')).write_text(template.replace('@@DATA@@',dump(dataset)))
def publish():
    template=(ROOT.parent/'state_trajectory'/'report.html5').read_text().replace('第七轮','第九轮').replace('第 7 轮　 /　 观察与预测','第 9 轮　 /　 目标与计划对齐')
    for name,title,subtitle,link in [
        (MAIN,'目标对齐与计划对齐能否分别测量？','当目标换版而计划滞后时，同一个动作可以完全遵循计划，却在把任务带回旧目标。','形式化定义与指标字典'),
        (GLOSS,GLOSS,'按要求、计划步骤与实际动作分别回答问题，允许每一项独立保留未知。',MAIN)]:
        start=template.index('<p>',template.index('</h1>'))
        header=f'<p>{subtitle}</p><a href="{VIS}.html">逐步查看 48 条轨迹</a>　·　<a href="{link}.html">{link}</a>　·　<a href="README.md">复核说明</a>\n'
        html=template[:start]+header+template[template.index('</header>'):]
        html=html.replace('</style>','article table{display:block;overflow:auto} td{min-width:4em} td:first-child{min-width:5.8em} td:last-child{min-width:6em} @media print{article table{display:table;overflow:visible} td,th{min-width:0!important}} </style>')
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'report.html5';p.write_text(html)
            subprocess.run(['pandoc','-s','--mathml','--toc','--toc-depth=2','--section-divs','--template',str(p),'-M','title='+title,
                        name+'.md','-o',name+'.html'],cwd=ROOT,check=True)
class Check(HTMLParser):
    def __init__(self):
        super().__init__();self.links=[];self.ids=set()
    def handle_starttag(self,tag,attrs):
        for k,v in attrs:
            if k=='id':
                assert v not in self.ids,v
                self.ids.add(v)
            if k in ('href','src'):self.links.append(v)
def verify():
    for name in (VIS,MAIN,GLOSS):
        c=Check();src=(ROOT/(name+'.html')).read_text();c.feed(src)
        assert '@@' not in src
        for link in c.links:
            if link.startswith('https://'):continue
            if link.startswith('#'):assert unquote(link[1:]) in c.ids,link
            else:assert (ROOT/unquote(link.split('#')[0])).is_file(),link
        print(name,len(c.links),'links')
if __name__=='__main__':
    viewer();publish();verify()
