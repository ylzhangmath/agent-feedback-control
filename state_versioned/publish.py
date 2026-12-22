"""Build offline reading pages using the repository's round 7 style."""
from verify11 import read
from workspace import *
from collections import defaultdict
from html.parser import HTMLParser
from urllib.parse import unquote
import subprocess,tempfile
MAIN='第十一轮实验报告';VIEW='记忆下界与协作轨迹'
def html_data():
    data=defaultdict(dict);traces=defaultdict(list)
    for r in read('minimum')+read('scope'):
        if r.get('monitor')=='both':continue
        key=r['modes']+r.get('writers','2')+r.get('query','A')
        data[key][r['interface']]=[int(r[k]) for k in ('now','recursive','bits')]
    live={r['key']:r['events'] for r in loadlines(DATA/'live.jsonl')}
    ws={(r['key'],int(r['step'])):r for r in read('writes') if r['actor']=='0'}
    def action(x):
        if not x:return '·'
        return ('准备 ' if x[0]=='prepare' else '')+f'{x[1]} → {x[2]}'
    for r in read('rounds'):
        key=r['key'];k=int(r['step']);e=live[key][k-1];a=ws.get((key,k))
        m=e['edit'];evt='·'
        if m:
            kind,idx,patch,yes=m
            evt='未批准' if not yes else '更新 '+','.join(str(i) for i,b in patch) if kind=='set' else f'撤 v{idx} 的 {patch[0]}'+('' if r['changed'] else '（值未变）')
        reason={'never_valid':'从未生效','other_author':'前一笔来自 B','overwritten':'被 B 覆盖','ok':'·'}
        traces[key].append([k,evt,action(e['peer']),action(e['action']),r['g'][e['action'][1]],
           int(a['D0']) if a else '·',int(a['D']) if a else '·',int(r['O']),
           '·' if not e['offers'] else ('AB'[e['winner']] if int(r['R']) else '0'),reason[a['cause']] if a else '·'])
    return dump([data,traces])
def viewer():
    (ROOT/(VIEW+'.html')).write_text((ROOT/'viewer.in').read_text().replace('@@JSON@@',html_data()))
def page():
    src=(ROOT.parent/'state_trajectory/report.html5').read_text()
    src=src.replace('第七轮','第十一轮').replace('第 7 轮　 /　 观察与预测','第 11 轮　 /　 多版本与协作')
    a=src.index('<p>',src.index('</h1>'));b=src.index('</header>')
    src=src[:a]+'''<p>把需求的有效版本、产品的最后一次写入和每位执行者的上一次操作分开，才能说明三态记忆的边界。</p>
<a href="记忆下界与协作轨迹.html">切换观测与回看轨迹</a>　·　<a href="PROTOCOL.md">运行前协议</a>　·　<a href="README.md">数据与复算</a>
'''+src[b:]
    src=src.replace('</style>','article table{display:block;overflow:auto} td{min-width:4em} td:first-child{min-width:6em} td:last-child{min-width:5em} @media print{article table{display:table;overflow:visible}td,th{min-width:0!important}}</style>')
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'report.html5';p.write_text(src)
        subprocess.run(['pandoc','-s','--toc','--toc-depth=2','--section-divs','--mathml','--template',str(p),
             '-M','title=多人修改与部分撤销后，三态记忆还够吗？',MAIN+'.md','-o',MAIN+'.html'],cwd=ROOT,check=True)
class Check(HTMLParser):
    def __init__(self):
        super().__init__();self.ids=set();self.links=[]
    def handle_starttag(self,tag,attrs):
        for name,value in attrs:
            if name=='id':assert value not in self.ids;self.ids.add(value)
            if name in ('href','src'):self.links.append(value)
def verify_pages():
    for name in [MAIN,VIEW]:
        html=(ROOT/(name+'.html')).read_text()
        assert '@@JSON@@' not in html
        v=Check();v.feed(html)
        for link in v.links:
            if link.startswith('#'):assert unquote(link[1:]) in v.ids
            elif not link.startswith('https://'):assert (ROOT/unquote(link)).is_file(),link
        print(name,len(v.links),'links')
if __name__=='__main__':viewer();page();verify_pages()
