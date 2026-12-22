"""Build two standalone pages and reconcile every recommended path with the experiment."""
from control import *
from html.parser import HTMLParser
from urllib.parse import unquote
import subprocess,tempfile
MAIN='第十三轮实验报告'
VIEW='控制决策与六步回放'
METHODS=[('safe',99,'worst'),('plus2',2,'worst'),('plus1',1,'worst'),('exact',0,'worst'),
         ('joint',99,'joint'),('first',99,'first')]
def viewer():
    data=defaultdict(list)
    pay={(r['key'],int(r['k']),r['method']):r for r in table('policies')}
    budget={m:[int(x['guaranteed']) for x in table('budgets') if x['method']==m] for m,_,_ in METHODS}
    curves={m:[int(x['delta']) for x in table('curves') if x['group']=='all' and x['method']==m] for m in ('safe','exact','both','fix','plan')}
    branch=defaultdict(lambda:defaultdict(list))
    for x in table('followup'):
        branch[x['key'],int(x['k'])][x['arm']].append([int(x['passed']),int(x['legal']),x['board'],x['goal']])
    loss={(x['key'],int(x['k'])):[x['cause'],int(x['first_loss'])] for x in table('persistence')}
    n=0
    for t,k,o,ps,full in cases():
        key=t['key'];p=Problem(o);K=p.K;api=Archive(K,ps,full)
        chains={}
        for name,slack,mode in METHODS:
            tree=Tree(p,slack,mode);s=K.root
            route=[];paid=0;history=[]
            ref=pay[key,k,name]
            while True:
                v,a=tree.solve(s)
                stage=[s.bit_count(),symbols(K.certain(s)),v]
                if isinstance(a,Command):
                    route.append(stage+[a.text(),v,None])
                    assert (a.text(),paid,'|'.join(history),v)==(ref['command'],int(ref['q']),ref['path'],int(ref['intervention']))
                    break
                reply=api.payload[a] if a<tree.all else api.v
                route.append(stage+[tree.names[a],tree.price[a],reply])
                paid+=tree.price[a];history.append(tree.names[a])
                s&=api.answer(K,a)
            assert route[0][2]==int(ref['guarantee'])
            chains[name]=route;n+=1
        flags=[int(any(m==K.root for c,a,m in p.options(x))) for x in (99,0)]
        data[key].append([p.op,p.j,t['permit'],[h.name() for h in K.gaps],flags,symbols(full.y),p.best[api.idx].text(),
                          chains,branch.get((key,k)),loss.get((key,k))])
    payload=dump([data,budget,curves])
    (ROOT/(VIEW+'.html')).write_text((ROOT/'viewer.in').read_text().replace('@@JSON@@',payload))
    print(n,'paths;',len(branch),'forked checkpoints')
def page():
    src=(ROOT.parent/'state_trajectory/report.html5').read_text()
    src=src.replace('第七轮','第十三轮').replace('第 7 轮　 /　 观察与预测','第 13 轮　 /　 诊断与控制')
    a=src.index('<p>',src.index('</h1>'));b=src.index('</header>')
    src=src[:a]+'''<p>同一个检查点上，能判断原因、能下达合格指令、能避免多余干预，分别需要多少信息？再从 144 个检查点出发，观察六步之后还保留了多少纠偏收益。</p>
<a href="控制决策与六步回放.html">切换预算与查看六步分叉</a>　·　<a href="PROTOCOL.md">运行前协议</a>　·　<a href="README.md">复算说明</a>
'''+src[b:]
    src=src.replace('</style>','article table{display:block;overflow:auto} td{min-width:4em} td:first-child{min-width:6em} td:last-child{min-width:5em} @media print{article table{display:table;overflow:visible}td,th{min-width:0!important}}</style>')
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'report.html5';p.write_text(src)
        subprocess.run(['pandoc','-s','--toc','--toc-depth=2','--section-divs','--mathml','--template',str(p),
             '-M','title=诊断仍有分歧，何时可以停止观测？',MAIN+'.md','-o',MAIN+'.html'],cwd=ROOT,check=True)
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
            else:assert (ROOT/unquote(link)).is_file(),link
        print(name,len(v.links),'links')
if __name__=='__main__':viewer();page();verify_pages()
