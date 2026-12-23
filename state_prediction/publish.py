"""Interactive reading view from frozen predictions, with local evidence links."""
import sys
import subprocess
import runpy
from live import ROOT,REPO,OUT,r,m
from risk import KEYS
from streams import replay,controlled

sys.path.insert(0,str(REPO/'state_dual'))
Check=runpy.run_path(str(REPO/'state_dual/publish.py'))['Check']
sys.path.pop(0)
DOC='第十九轮实验报告'


def panels():
    risk={}
    effects={}
    for name in ('risk','effects'):
        for x in r.read(OUT/(name+'.csv')):
            if x['view']!='all' or x['target'] not in KEYS or x['part'].startswith('x'):
                continue
            key=x['part']+x['target']
            if name=='risk':
                risk.setdefault(key,{k:float(x[k]) for k in ['n','rate','groups']})[x['model']]=float(x['brier'])
            else:
                effects.setdefault(key,{})[x['base']+'/'+x['rich']]=[
                    *[float(x[k]) for k in ['delta','lo','hi']],x['verdict']]
    trace=[]
    run=next(replay('C'))
    assert run[2]=='software-r19-C-00'
    frames,_=controlled(run)
    data={(x['part'],x['k'],x['target']):x for x in r.compressed(OUT/'points.jsonl.gz')
           if x['rid']=='C/'+run[2] and x['part'] in ('C','M')}
    for i,z in enumerate(frames):
        if ('C',i+1,'P10') not in data:
            continue
        j=min(i+10,len(frames)-1)
        case=dict(k=i+1,now=z['M1'],end=j+1,then=frames[j]['M1'])
        for p in ['C','M']:
            case[p]={label:data.get((p,i+1,label)) for label in KEYS}
        trace.append(case)
    assert len(risk)==len(effects)==21 and len(trace)==35
    raw=m.pack(dict(risk=risk,effects=effects,trace=trace)).replace('<',r'\u003c')
    return (ROOT/'panel.in').read_text().replace('@@DATA@@',raw)


def build(check=False):
    title='哪些状态能提前看出进展、回退与成功？'
    html=subprocess.run(['pandoc','-s','-f','markdown-smart','--toc','--toc-depth=2','--section-divs',
       '--template=../state_trajectory/report.html5','-M','title='+title],cwd=ROOT,
       input=(ROOT/(DOC+'.md')).read_text(),capture_output=True,text=True,check=True).stdout
    head=f"""<header><small>反馈控制子系统　/　阶段二　/　第十九轮</small>
<h1>{title}</h1>
<p>用 88 条新执行和 17,508 条公开轨迹，比较简单基线、候选状态与近期历史。</p>
<a href="#compare">对照预测增量</a>　·　<a href="#case">逐步查看反例</a>　·　<a href="README.md">数据与复核</a></header>"""
    html=html.split('<header>')[0]+head+html.split('</header>')[1]
    style,panel=panels().split('</style>')
    first,second=panel.split('@@SPLIT@@')
    html=html.replace('第七轮　/　目录','第十九轮　/　目录').replace('</style>',style.split('<style>')[1]+'</style>')
    html=html.replace('<!-- COMPARE -->',first).replace('<!-- CASE -->',second)
    html='\n'.join(s.rstrip() for s in html.splitlines())+'\n'
    checklinks=Check()
    checklinks.feed(html)
    for url in checklinks.refs:
        if url.startswith('#'):
            assert url[1:] in checklinks.ids,url
        else:
            assert (ROOT/url).exists(),url
    assert '@@' not in html and {'case','compare'}<=checklinks.ids
    output=ROOT/(DOC+'.html')
    if check:
        assert output.read_text()==html
    else:
        output.write_text(html)
    print('Checked',len(checklinks.refs),'links and anchors')


if __name__=='__main__':
    build('--check' in sys.argv)
