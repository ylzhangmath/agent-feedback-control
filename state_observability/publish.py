"""Bundle the R8 report and a local, dependency-free budget lookup."""
from pathlib import Path
import csv,json,subprocess
ROOT=Path(__file__).resolve().parent
def package():
    cases={}
    for row in csv.DictReader(open(ROOT/'历史预算速查.csv',encoding='utf-8-sig')):
        key=row['样本']+' · '+row['分层']
        a=cases.setdefault(key,[])
        assert row['截面上限']=='S'+str(len(a)//5)
        assert int(row['历史步数上限'])==[0,1,3,5,9][len(a)%5]
        a.append([float(row[x]) for x in ['额外误差','同时下限','同时上限']]+
                 [row[x] for x in ['界限0.005','界限0.010','界限0.020']])
    assert len(cases)==65 and all(len(a)==20 for a in cases.values())
    template=(ROOT.parent/'state_trajectory/report.html5').read_text()
    template=(template.split('<nav aria-label')[0].replace('</style>',"""
#lookup{border:1px solid var(--rule);border-radius:9px;padding:1em;margin:1em 0}
#lookup select{color:var(--ink);background:var(--surface);font:inherit;border:1px solid var(--rule);border-radius:5px;max-width:100%;padding:.3em}
#lookup label{font-size:.92rem;font-weight:600;margin-right:1em;display:inline-block}
#lookup td,#lookup th{min-width:5em;text-align:center}
#lookup .yes{background:var(--wash);color:var(--accent);font-weight:600}
#lookup .no{color:#be4931;font-weight:600}
#lookup .memo{font-size:.83rem;color:var(--dim);line-height:1.5}
#lookup .bounds{display:block;font-size:.8em;color:var(--dim);font-weight:400}
@media print{#lookup{display:none}}
</style>""")+"""<nav aria-label="报告目录"><small>第八轮　/　目录</small>
$table-of-contents$
</nav>
<article>
<header>
<small>反馈控制子系统　 /　 第 8 轮　 /　 同一检查点配对研究</small>
<h1>$title$</h1>
<p>固定执行者、任务、时刻和后续结果，逐层揭示当前信息。观察者只预测，不改变轨迹。</p>
<a href="#lookup">查阅历史预算</a>　·　<a href="同点观测对照.csv">观测结果</a>　·　<a href="历史预算速查.csv">预算表</a>　·　<a href="README.md">复核说明</a>
</header>
$body$
</article>
</main>
</body></html>""")
    (ROOT/'report.html5').write_text(template+'\n')
    subprocess.run(['pandoc','第八轮实验报告.md','--standalone','--toc','--toc-depth=2','--section-divs','--template=report.html5',
        '--metadata','title=当前看得更全，过去就能记得更少吗？','-o','第八轮实验报告.html'],cwd=ROOT,check=True)
    page=ROOT/'第八轮实验报告.html'
    insert="""<aside id="lookup" hidden>
<h3>按任务、阶段和误差要求查阅预算</h3>
<label>样本与分层<br><select id="population"></select></label>
<label>容忍的额外误差<br><select id="tolerance"><option>0.005</option><option selected>0.010</option><option>0.020</option></select></label>
<p class="memo">各格为相对共同参照的额外 Brier 误差。下方是 95% 同时区间，在每个分层的 20 种组合内计算，固定折外预测。负值表示在留出样本上误差较小。结果允许忽略新增截面与历史。</p>
<div aria-live="polite" style="overflow-x:auto"><table><thead><tr><th>可读至</th><th>零历史</th><th>至多 1 步</th><th>至多 3 步</th><th>至多 5 步</th><th>至多 9 步</th></tr></thead><tbody id="values"></tbody></table></div>
<p class="memo">达界表示区间上限低于容忍差，超界表示下限高于容忍差，未决表示证据不足，稀少表示样本覆盖不足。9 步在 S3 下等于参照。此表未包含重新拟合的不确定性，详见正文。</p>
</aside>
<script>
(function(){
const data=ROWS, el=(id)=>document.getElementById(id);
const source=el('population'), tol=el('tolerance');
for(const key of Object.keys(data)){const o=document.createElement('option');o.value=key;o.textContent=key;source.append(o);}
source.value="TALES 净涨分 · 总体";
function refresh(){
const cells=data[source.value];const section=el('values');section.replaceChildren();
for(let i=0;i<4;i++){
const row=document.createElement('tr');const first=document.createElement('th');first.textContent='S'+i;first.scope='row';row.append(first);
for(const c of cells.slice(i*5,i*5+5)){
const td=document.createElement('td'),s=c[3+tol.selectedIndex];td.className=s==='达界'?'yes':s==='超界'?'no':'';
td.textContent=s+' '+c[0].toFixed(4);
const small=document.createElement('span');small.className='bounds';small.textContent='['+c[1].toFixed(4)+', '+c[2].toFixed(4)+']';
td.append(small);row.append(td);
}
section.append(row);
}
}
source.onchange=tol.onchange=refresh;refresh();el('lookup').hidden=false;
})();
</script>""".replace('ROWS',json.dumps(cases,ensure_ascii=False).replace('<',r'\u003c'))
    body=page.read_text()
    assert body.count('<!-- R8LOOKUP -->')==1
    page.write_text(body.replace('<!-- R8LOOKUP -->',insert))
if __name__=='__main__':package()
