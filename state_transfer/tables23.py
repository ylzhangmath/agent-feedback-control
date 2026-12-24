"""Readable tables. Absolute Brier and paired deltas have different signs."""
from records import *

def render(out=ROOT):
    lines=['# 留出结果速查','',
      '均为独立事件读出。Brier 越小越好。表中 Δ 为目标重训时 simple 减 history，正数有利于历史。末列为零样本相对重训增加的损失，同点配对。* 表示簇支持不足。Q 为全部留出 Qwen 型号。覆盖为目标重训可计算率，不能作为概率许可。','']
    def table(header,rows):
        lines.extend(['|'+'|'.join(header)+'|','|'+'|'.join(['---']*len(header))+'|'])
        lines.extend('|'+'|'.join(map(str,row))+'|' for row in rows)
        lines.append('')
    def read(name):
        return list(r.read(OUT/(name+'.csv')))
    groups=['A','B','C','S','X','SQ','XQ']
    def group(v):
        return v['part']+('Q' if v['role']=='2' else '')
    risk={(v['target'],group(v),v['mode'],v['layer']):v for v in read('risk')}
    delta={(v['target'],group(v),v['contrast']):v for v in read('effects')}
    def n(x):
        return f'{float(x):.4f}' if x!='' else '—'
    def pair(a):
        return n(a['delta'])+f" [{n(a['lo'])}, {n(a['hi'])}]"+(' *' if a['adequate']=='0' else '')
    agg=[]
    for t in TARGETS:
        lines.extend(['## '+t,''])
        rows=[]
        for g in groups:
            k=risk[t,g,'retrain','history']
            v=delta[t,g,'history/simple']
            rows.append([g,k['n'],n(k['coverage']),n(risk[t,g,'retrain','simple']['brier']),
                        *[n(risk[t,g,mode,'history']['brier']) for mode in ['domain','zero','few','retrain']],
                        pair(v),n(delta[t,g,'retrain/zero']['delta'])])
        table('组 点 覆盖 简单 同族 零样本 八题 重训 增量与区间 零样本代价'.split(),rows)
        for mode in ['domain','zero','few','retrain']:
            z=[risk[t,g,mode,'history'] for g in groups[:5]]
            b=[float(v['brier']) for v in z]
            agg.append([t,mode,n(np.mean(b)),groups[np.argmax(b)],n(max(b)),n(min(float(a['coverage']) for a in z))])
    lines.extend(['## 常规五域等权，含描述组','',
                  '按域内可算点汇总，A 的终局重训只覆盖 16/24，严谨的差值只看上表配对列。',''])
    table('目标 模式 均值 最差域 最差Brier 最低覆盖'.split(),agg)
    lines.extend(['## 六步事件，目标重训的历史方法',''])
    table('事件 组 总数 报警 精确率 事件召回 误报每百步 提前中位步'.split(),
          [[v['target'],group(v),v['events'],v['alerts'],*[n(v[k]) for k in ('precision','recall','false100','median')]]
           for v in read('alerts') if v['mode']=='retrain' and v['layer']=='history'])
    (out/'第二十三轮结果表.md').write_text('\n'.join(lines))


if __name__=='__main__':
    render()
