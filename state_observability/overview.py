"""Chinese summary tables. Never compare the three targets by their absolute error."""
from models import *
import csv
def dump(file,rows):
    with (HERE/file).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator='\n')
        w.writeheader();w.writerows(rows)
def entries(g,k):return list(csv.DictReader(open(OUT/(g+'_'+k+'.csv'))))
def name(sec):
    return {'all':'总体','switch':'相邻阶段变化','same':'相邻阶段相同','before_deadline':'排除截止窗口',
        'full_window':'未来足十步','without_simon':'排除 Simon 系列','phase/act':'实施','phase/reject':'拒绝',
        'phase/other':'其他','phase/explore':'查看或移动','phase/build':'构建','phase/integrate':'整合',
        'phase/repair':'修复','phase/edit':'编辑','phase/test':'检查','kind/schema':'字段迁移','kind/ledger':'对账',
        'kind/schedule':'排程'}.get(sec,sec)
def fmt(x):return round(float(x),6)
def decision(r,tau):
    if int(r['sparse']):return '稀少'
    if float(r['sim_hi'])<tau:return '达界'
    if float(r['sim_lo'])>tau:return '超界'
    return '未决'
def summary():
    results=[];limits=[]
    for g,label in [('executions','本地保留进展'),('public','TALES 净涨分'),('software','OpenHands 交付')]:
        table=entries(g,'contrasts')
        lookup={(r['section'],r['level'],r['contrast']):r for r in table}
        for (sec,l,c),r in lookup.items():
            if l not in LEVELS or c!='D':continue
            row=dict(样本=label,分层=name(sec),任务数=r['tasks'],窗口数=r['windows'],正例数=r['positive'],截面=l,
                     仅截面=fmt(r['a']),加九步历史=fmt(r['b']),历史增益=fmt(r['delta']),下限=fmt(r['lo']),上限=fmt(r['hi']))
            for key,word in [('Z','旧状态'),('G','变化'),('R','重复'),('F','无效反馈'),('P','操作')]:
                for prefix,title in [('only_','单加'),('exclude_','禁用损失')]:
                    z=lookup.get((sec,l,prefix+key))
                    row[title+word]=fmt(z['delta']) if z else ''
            row['稀少']=r['sparse']
            results.append(row)
        for r in entries(g,'budgets'):
            if r['mode']!='available' or r['reference']!='common':continue
            row=dict(样本=label,分层=name(r['section']),截面上限=r['level'],历史步数上限=r['k'],
                预测误差=fmt(r['brier']),共同参照=fmt(r['ref_brier']),额外误差=fmt(r['loss']),
                同时下限=fmt(r['sim_lo']),同时上限=fmt(r['sim_hi']))
            for t in [.005,.01,.02]:row[f'界限{t:.3f}']=decision(r,t)
            limits.append(row)
    dump('同点观测对照.csv',results)
    dump('历史预算速查.csv',limits)
    print(len(results),len(limits))
if __name__=='__main__':summary()
