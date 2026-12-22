"""Build a standalone report and a local interactive query replay from the frozen tapes."""
from policy import *
from html.parser import HTMLParser
from urllib.parse import unquote
import subprocess,tempfile
MAIN='第十二轮实验报告'
VIEW='观测决策与轨迹'

def graph(K,api):
    # Only outcome edges on this frozen tape are displayed. Prices and recommendations
    # are optimized across *all* possible outcomes before looking up the displayed edge.
    policy=Solver(K)
    states={};nodes=[]
    def visit(s):
        if s in states:return states[s]
        idx=states[s]=len(nodes)
        worst,_,i=policy.opt(s)
        actions=[]
        labels=sorted(set(symbols(K.y[j]) for j in range(K.n) if (s>>j)&1))
        rec=[policy.limited(s,b)[3] if b<worst else i for b in range(6)]
        nodes.append([s.bit_count(),labels,symbols(K.certain(s)),worst,rec,actions])
        if worst:
            for a,n in enumerate(policy.names):
                if a==policy.all:bound=policy.cost[a]
                else:
                    z=K.split(s,a)
                    if len(z)<2:continue
                    bound=policy.cost[a]+max(policy.opt(u)[0] for u in z)
                target=s&api.answer(K,a)
                assert 0<target<s
                actions.append([a,bound,visit(target)])
        else:assert K.certain(s)==K.y[api.idx]
        return idx
    assert visit(K.root)==0
    return [policy.names,policy.cost,list(api.payload)+[api.v],nodes]
def viewer():
    all_tasks=defaultdict(list)
    trace={(r['key'],int(r['k'])):r for r in read('trace') if r['profile']=='mixed'}
    paths={(r['key'],int(r['k']),int(r['wait'])):r for r in read('wait_paths')}
    for t,es in logs():
        for k,((start,exact),ps) in enumerate(zip(checkpoints(t,es),flight(t,es,'mixed')),1):
            row=trace[t['key'],k]
            sample=[row['truth'],row['arrival'],row['ordered'],[]]
            for w in (0,1,3):
                v=visible(start,t['permit'],k,ps,w)
                K=Knowledge(v);api=Archive(K,ps,exact)
                g=graph(K,api)
                ref=paths[t['key'],k,w]
                assert (g[-1][0][2],g[-1][0][3])==(ref['after'],int(ref['worst']))
                at=total=0;names=[]
                while g[-1][at][3]:
                    j=g[-1][at][4][5]
                    names.append(g[0][j]);total+=g[1][j]
                    at=next(a[2] for a in g[-1][at][-1] if a[0]==j)
                assert ('/'.join(names),total)==(ref['path'],int(ref['spent']))
                sample[3].append(g)
            all_tasks[t['key']].append(sample)
    panel=[[r[k] for k in ['guarantee_possible','complete','spent','D','O','R']] for r in read('frontier') if r['method']=='budget']
    data=dump([panel,all_tasks])
    (ROOT/(VIEW+'.html')).write_text((ROOT/'viewer.in').read_text().replace('@@JSON@@',data))
    print('validated 5184 query graphs',len(data),'characters')
def page():
    src=(ROOT.parent/'state_trajectory/report.html5').read_text()
    src=src.replace('第七轮','第十二轮').replace('第 7 轮　 /　 观察与预测','第 12 轮　 /　 状态估计与主动观测')
    a=src.index('<p>',src.index('</h1>'));b=src.index('</header>')
    src=src[:a]+'''<p>在 48 条冻结执行轨迹的 1,728 个检查点上，分别改变消息的完整性、送达时间和先后顺序，找出必须暂缓判断的情形，并计算消除歧义所需的最低保证成本。</p>
<a href="观测决策与轨迹.html">亲自选择补查记录</a>　·　<a href="PROTOCOL.md">运行前协议</a>　·　<a href="README.md">复算说明</a>
'''+src[b:]
    src=src.replace('</style>','article table{display:block;overflow:auto} td{min-width:4em} td:first-child{min-width:6em} td:last-child{min-width:5em} @media print{article table{display:table;overflow:visible}td,th{min-width:0!important}}</style>')
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)/'report.html5';p.write_text(src)
        subprocess.run(['pandoc','-s','--toc','--toc-depth=2','--section-divs','--mathml','--template',str(p),
             '-M','title=消息不全时，何时能判断，何时值得补查？',MAIN+'.md','-o',MAIN+'.html'],cwd=ROOT,check=True)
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
