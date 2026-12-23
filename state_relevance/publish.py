"""Portable Chinese research report. Render interactive views from the checked tables."""
import sys
import subprocess
import runpy
import common as c

Check=runpy.run_path(str(c.REPO/'state_dual/publish.py'))['Check']
DOC='第十七轮实验报告'
TITLE='这条新信息，究竟帮到了哪项未完成的任务？'
NAMES={'all':'全体读取','20+':'至少 20 步','fresh':'新增信息','other':'其余读取',
       'bfcl':'多轮工具','tau2_airline':'航空','tau2_retail':'零售','tau2_telecom':'电信','research':'信息研究'}


def records(path):
    with path.open() as f:
        return list(c.csv.DictReader(f,delimiter='\t' if path.suffix=='.tsv' else ','))


def panels():
    lookup={name:{r['id']:r['basis'] for r in records(c.DATA/(name+'.tsv'))} for name in ['audit','recheck']}
    cases={}
    options=[]
    for r in records(c.OUT/'audit.csv'):
        k=r['id']
        options.append(f'<option value="{k}"'+(' selected' if k=='C25' else '')+
                       f'>{k}　{NAMES[r["domain"]]}</option>')
        cases[k]=dict(**{name:r[name] for name in ['blind','extra','expert','qwen','smol']},
                    basis=lookup['audit'][k],detail=lookup['recheck'].get(k,''))
    risk={k:{} for k in NAMES}
    for r in records(c.OUT/'selective.csv'):
        if r['method'] not in ('K','full','gate') or r['rate']=='matched':
            continue
        k='gate' if r['method']=='gate' else '/'.join([r['split'],r['method'],r['rate']])
        risk[r['subset']][k]={x:float(r[x]) for x in ['risk','errors','n','decided','U_P','N_n']}
    assert len(cases)==60 and all(len(v)==17 for v in risk.values())
    data=c.pack(dict(cases=cases,risk=risk)).replace('<',r'\u003c')
    domains=''.join(f'<option value="{k}">{v}</option>' for k,v in NAMES.items())
    return (c.ROOT/'panel.in').read_text().replace('@@IDS@@',''.join(options)).replace(
        '@@DOMAINS@@',domains).replace('@@DATA@@',data)


def build():
    md=(c.ROOT/(DOC+'.md')).read_text()
    html=subprocess.run(['pandoc','-s','-f','markdown-smart','--toc','--toc-depth=2','--section-divs',
        '--template=../state_trajectory/report.html5','-M','title='+TITLE],cwd=c.ROOT,
        input=md,capture_output=True,text=True,check=True).stdout
    header=f"""<header><small>反馈控制子系统　/　第十七轮　/　状态度量</small>
<h1>{TITLE}</h1>
<p>在订单排查、设备诊断、信息检索和物品放置中，检查准备是否有效、何时应保留待定。</p>
<a href="#cases">复查 60 个案例</a>　·　<a href="#risk">调整判定覆盖</a>　·　<a href="README.md">数据与复算</a></header>"""
    html=html.split('<header>')[0]+header+html.split('</header>')[1]
    html=html.replace('第七轮　/　目录','第十七轮　/　目录')
    style,body=panels().split('</style>')
    cases,risk=body.split('@@SPLIT@@')
    css=style.split('<style>')[1]+"""article a{overflow-wrap:anywhere}article table{display:block;overflow-x:auto}
article td:first-child{min-width:6em}td:not(:first-child),th{min-width:5em}
@media print{article table{display:table}article td:first-child,td:not(:first-child),th{min-width:0}}"""
    html=html.replace('</style>',css+'</style>').replace('<!-- CASES -->',cases).replace('<!-- RISK -->',risk)
    html='\n'.join(s.rstrip() for s in html.splitlines())+'\n'
    check=Check()
    check.feed(html)
    for url in check.refs:
        if url.startswith('#'):
            assert url[1:] in check.ids,url
        elif not url.startswith('https://'):
            assert (c.ROOT/url).is_file(),url
    assert '@@' not in html
    target=c.ROOT/(DOC+'.html')
    if '--check' in sys.argv:
        assert html==target.read_text()
    else:
        target.write_text(html)
    print('Checked',len(check.refs),'links and anchors')


if __name__=='__main__':
    build()
