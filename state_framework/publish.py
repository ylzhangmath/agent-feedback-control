"""One self-contained reading view. Local paths link to raw evidence."""
import runpy
import subprocess
import sys
import runs as r
import catalog

sys.path.insert(0,str(r.REPO/'state_dual'))
Check=runpy.run_path(str(r.REPO/'state_dual/publish.py'))['Check']
sys.path.pop(0)
DOC='状态度量框架-v2.0-rc1'


def build(check=False):
    tasks=dict(A='schema-008.0',B='software03',C='software00')
    runs={k:[] for k in tasks}
    profiles={}
    for z in r.compressed(r.DATA/'closed.jsonl.gz'):
        if tasks[z['part']]==z['rid']:
            runs[z['part']].append(z)
    for z in r.compressed(r.DATA/'visibility.jsonl.gz'):
        if z['rid']==tasks['C']:
            profiles.setdefault(z['profile'],[]).append(z)
    for rows in [*runs.values(),*profiles.values()]:
        assert len(rows)>0 and [z['k'] for z in rows]==list(range(1,len(rows)+1))
    data=r.m.pack(dict(items=catalog.registry(),runs=runs,profiles=profiles)).replace('<',r'\u003c')
    panel=(r.ROOT/'panel.in').read_text().replace('@@DATA@@',data)
    css,panel=panel.split('</style>')
    book,trace=panel.split('@@SPLIT@@')
    sources=[DOC,'第十八轮实验报告','第二阶段路线图']
    md='\n\n'.join((r.ROOT/(doc+'.md')).read_text() for doc in sources)
    md=md.replace('# Agent Long-Horizon Task State Measurement Framework v2.0','# 阶段决策')
    title='Agent 长程任务状态度量框架 v2.0 RC1'
    html=subprocess.run(['pandoc','-s','-f','markdown-smart','--toc','--toc-depth=2','--section-divs',
        '--template=../state_trajectory/report.html5','-M','title='+title],cwd=r.ROOT,
        input=md,capture_output=True,text=True,check=True).stdout
    header=f"""<header><small>反馈控制子系统　/　阶段一　/　第十八轮</small>
<h1>{title}</h1>
<p>Agent Long-Horizon Task State Measurement Framework · 候选版</p>
<p>208 条受控模型执行 · 11,143 个检查点 · 6 组核心记录</p>
<a href="#directory">查指标字典</a>　·　<a href="#traces">回放同一检查点</a>　·　<a href="README.md">复算与边界</a></header>"""
    html=html.split('<header>')[0]+header+html.split('</header>')[1]
    html=html.replace('第七轮　/　目录','状态度量　/　目录')
    html=html.replace('</style>',css.split('<style>')[1]+'</style>')
    html=html.replace('<!-- DICTIONARY -->',book).replace('<!-- REPLAY -->',trace)
    html='\n'.join(s.rstrip() for s in html.splitlines())+'\n'
    tracker=Check()
    tracker.feed(html)
    for url in tracker.refs:
        if url.startswith('#'):
            assert url[1:] in tracker.ids,url
        else:
            assert (r.ROOT/url).is_file(),url
    assert '@@' not in html and {'directory','traces'}<=tracker.ids
    output=r.ROOT/(DOC+'.html')
    if check:
        assert html==output.read_text()
    else:
        output.write_text(html)
    print('Checked links and anchors',len(tracker.refs))


if __name__=='__main__':
    build('--check' in sys.argv)
