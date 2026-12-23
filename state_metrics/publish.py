"""Publish the review from Markdown and existing case illustrations. No external requests."""
from examples import ROOT,examples,read_csv
from pathlib import Path
import subprocess,tempfile,json,re
from urllib.parse import unquote
from html.parser import HTMLParser
NAME='度量系统候选指标'
STYLES="""
article table{display:block;overflow:auto}td{min-width:5em}td:first-child{min-width:4em}td:last-child{min-width:6em}
#measure{background:var(--wash);padding:18px;border:1px solid var(--rule);border-radius:12px;margin:22px 0;font-size:.96rem}
#measure select,#measure button{font:inherit;color:var(--ink);border:1px solid var(--rule);padding:7px 10px;background:var(--surface);border-radius:7px;cursor:pointer}
#measure button:disabled{opacity:.5;cursor:default}#measure select{max-width:100%;flex:auto}
.examples{display:flex;flex-wrap:wrap;align-items:center;gap:8px}.examples label{width:100%}
#source,#basis,.legend{font-size:.9em;color:var(--dim);margin:10px 0}
#reading{font-size:1.08rem;font-weight:650}#items{display:grid;grid-template-columns:repeat(8,minmax(0,1fr));gap:5px;margin:14px 0 8px}
#items span{border-radius:6px;text-align:center;padding:7px 0;font-variant-numeric:tabular-nums}
.c0{color:#034a39;background:#c6ecdc}.c1{background:#f9ddd0;color:#8a3216}.c2{background:#faedc7;color:#684b03}
#changes,#fields div{background:var(--surface);padding:12px;border-radius:8px}
#fields{display:grid;grid-template-columns:repeat(2,1fr);gap:8px;margin-top:8px}#fields span{display:block;color:var(--dim);font-size:.87rem}
#reason{border-left:3px solid var(--accent);padding-left:12px}
#measure summary{cursor:pointer}#raw{font-size:.85rem;max-height:280px;overflow:auto;white-space:pre-wrap}
@media(max-width:700px){#items{grid-template-columns:repeat(4,minmax(0,1fr))}#measure{padding:12px}#fields{grid-template-columns:1fr}}
@media print{article table{display:table;overflow:visible}td,th{min-width:0!important}#measure{display:none}}
"""
class Links(HTMLParser):
    def __init__(self):
        super().__init__();self.ids=set();self.refs=[]
    def handle_starttag(self,tag,attrs):
        for k,v in attrs:
            if k=='id':
                assert v not in self.ids,v
                self.ids.add(v)
            if k in ('src','href'):self.refs.append(unquote(v))
def verify():
    data=(ROOT/(NAME+'.html')).read_text()
    parser=Links();parser.feed(data)
    for url in parser.refs:
        if url.startswith('#'):assert url[1:] in parser.ids,url
        else:assert (ROOT/url).is_file(),url
    expected=json.loads((ROOT/'检查点示例.json').read_text())
    assert expected==json.loads(json.dumps(examples()))
    assert expected==json.loads(re.search('const cards=(.*);',data).group(1))
    fields=read_csv(ROOT/'候选指标字典.csv')
    assert [r['编号'] for r in fields]==['M1','M2','M3','M4','M5','M6','E','B']
    for r in fields:
        assert len(r)==13 and all(r.values()) and r['名称'] in data
        assert all(r['编号'] in x for x in expected)
    print('checked',len(parser.refs),'links,',len(fields),'definitions,',len(expected),'examples')
def run():
    src=(ROOT.parent/'state_trajectory/report.html5').read_text()
    src=src.replace('第七轮','度量体系').replace('第 7 轮　 /　 观察与预测','阶段一　 /　 候选口径 v0.1')
    a=src.index('<p>',src.index('</h1>'));b=src.index('</header>')
    src=src[:a]+'''<p>第 1 至 13 轮研究归纳　·　任务状态度量</p>
<a href="候选指标字典.csv">指标字典 CSV</a>　·　<a href="#measure">对照十二个检查点</a>　·　<a href="README.md">复核说明</a>
'''+src[b:]
    src=src.replace('</style>',STYLES+'</style>')
    with tempfile.TemporaryDirectory() as tmp:
        p=ROOT/(NAME+'.md');tpl=Path(tmp)/'report.html5'
        tpl.write_text(src)
        output=subprocess.check_output(['pandoc','-s','--toc','--toc-depth=2','--section-divs','--mathml',
               '--template',str(tpl),'-M','title=反馈控制子系统如何度量当前任务状态',str(p)],cwd=ROOT,text=True)
    payload=json.loads((ROOT/'检查点示例.json').read_text())
    panel=(ROOT/'panel.in').read_text().replace('@@CARDS@@',json.dumps(payload,ensure_ascii=False,separators=(',',':')))
    assert output.count('<!-- CHECKPOINTS -->')==1
    (ROOT/(NAME+'.html')).write_text(output.replace('<!-- CHECKPOINTS -->',panel))
    verify()
if __name__=='__main__':run()
