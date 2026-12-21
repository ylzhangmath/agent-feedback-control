"""One line per source × group, for readers. Positive differences favor additional history."""
from fit import *
from collections import defaultdict
def table():
    lines=[]
    for group,label in [('executions','本地里程碑保留'),('public','TALES 涨分'),('software','OpenHands 交付')]:
        rows=defaultdict(dict)
        for r in csv.DictReader(open(OUT/(group+'_contrasts.csv'))):
            if r.get('split','task')!='task' or r.get('target','y')!='y':continue
            section=r['section']
            if section=='finish_observed':continue
            key=r.get('contrast')
            if group=='software':
                if r['left']!='S':continue
                key='main' if r['right']=='L' else 'add_'+r['right']
            rows[section][key]=r
        for k,vals in rows.items():
            r=vals['main']
            a,b,c=[float(r[j]) for j in ['delta','lo','hi']]
            positive=int(r.get('positive',r.get('positives')))
            sparse=int(r['tasks'])<10 or min(positive,int(r['windows'])-positive)<10
            def criterion(tol):
                return '样本稀少' if sparse else '高于界' if b>tol else '低于界' if c<tol else '跨界'
            line={'样本及目标':label,'分层':k,'任务数':r['tasks'],'窗口数':r['windows'],'正例数':positive,
                  '仅截面误差':r['brier_left'],'加近期历史误差':r['brier_right'],'误差改善':a,'下限':b,'上限':c,
                  '0.005':criterion(.005),'0.010':criterion(.01),'0.020':criterion(.02)}
            for key,cn in [('add_SG','只加进展变化'),('add_SR','只加重复'),('add_SF','只加无效反馈'),('add_SP','只加操作路径'),
                           ('exclude_G','禁用进展损失'),('exclude_R','禁用重复损失'),('exclude_F','禁用反馈损失'),('exclude_P','禁用路径损失'),
                           ('loss_memory','递推版相对完整损失'),('loss_short','三步版相对完整损失')]:
                line[cn]=vals.get(key,{}).get('delta','')
            lines.append({key:round(float(z),6) if z!='' and j>=5 and j not in (10,11,12) else z for j,(key,z) in enumerate(line.items())})
    with open(BASE/'结果速查.csv','w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(lines[0]))
        writer.writeheader();writer.writerows(lines)
    print(len(lines),'comparisons')
if __name__=='__main__':table()

