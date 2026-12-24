"""Readable exact denominators for the predeclared secondary contrasts."""
from arena24 import r,ROOT,OUT

NAMES=dict(keep='继续',fixed='固定半程',rule='余量规则',forecast='联合预警',last='末窗',
           reserve='预警加保底',now='首信号立即写入',wait='首信号等一步',check='首信号查证')
AXES=dict(kind='工作区',cap='预算',stage='时段',zone='松弛量',signal='信号',original='被替换动作')
LEVELS=dict(neither='均未触发',rule_only='仅规则',forecast_only='仅预警',both='同时',
            schema='结构迁移',schedule='依赖排程',ledger='账目',early='初段',middle='中段',late='末段',
            reopen='重开',consult='检查',other='其他')


def n(x):
    return '—' if x=='' else f'{float(x):.5f}'


def render(out=ROOT):
    lines=['# 同一开局策略差与同点动作差','',
        '全体共 72 题。终验成功价值为 1，每次替换费 .02。表内净收益为每题均值。区间按[事前协议](PROTOCOL.md)计算。','']
    def read(s):
        return list(r.read(OUT/(s+'.csv')))
    def label(z):
        return NAMES[z['a']]+' − '+NAMES[z['b']]
    def section(title,note,head,rows):
        lines.extend(['## '+title,'',note,'','|'+'|'.join(head.split())+'|',
                      '|'+'|'.join(['---']*len(head.split()))+'|'])
        lines.extend('|'+'|'.join(map(str,row))+'|' for row in rows)
        lines.append('')
    def band(z,k):
        return '['+n(z[k+'_lo'])+', '+n(z[k+'_hi'])+']'
    section('策略汇总','受益和受损相对继续，以全部通过位计。付费持平仍有可能改变通过项数。',
            '策略 替换 成功 受益 受损 付费持平 平均通过比例 平均净收益',
            ([NAMES[z['mode']],int(float(z['changed'])),int(float(z['successes'])),z['wins'],z['losses'],z['paid_equal'],
              n(z['terminal']),n(z['net'])] for z in read('summary')))
    section('策略差','正值有利于前者。赢输以终验计。保守区间另计最坏成本幅度，重抽区间使用实付费用。',
            '比较 赢 输 平 终验率差 净差 配对重抽95% 保守95% 受损率上界',
            ([label(z),z['win'],z['lose'],z['same'],n(z['success']),n(z['net']),band(z,'boot'),
              band(z,'conservative'),n(z['loss_upper'])] for z in read('comparisons')))
    section('预警减规则','先按工作区和预算看，再按实付、实际时机说明差异来源。后两者为选择后的描述。'
            'paid 的前位为预警是否干预，后位为规则。timing 的 a 表示预警，b 表示规则。',
            '分层 条件 题数 赢 输 终验率差 净差 免监测净差',
            ([z['axis'],z['group'],z['n'],z['wins'],z['losses'],n(z['success']),n(z['net']),n(z['no_monitor'])]
             for z in read('slices') if z['a']=='forecast' and z['b']=='rule'))
    section('价格改变','沿用相同任务和行动。残值一列额外计入 .25 倍终局通过项比例。主口径不含残值。',
            '比较 单次费用 净差 免监测净差 加残值净差',
            ([label(z),z['fee'],n(z['net']),n(z['no_monitor']),n(z['residual'])]
             for z in read('prices') if z['a'] in ('forecast','rule') and z['b'] in ('rule','keep')))
    section('实际写入相对同点继续','按每个不同写入位置计算，含同题多处。不同维度不能相加。'
            '前三个增量为通过项数变化，局部净差为终验位差减 .02。观测已发生，局部比较不再扣监测费。'
            '选点依赖策略，不能推广到任意执行时刻。',
            '维度 条件 点数 题数 即时 六步 终点 赢 输 局部净差',
            ([AXES[z['axis']],LEVELS.get(z['group'],z['group']),z['n'],z['tasks'],
              n(z['delta1']),n(z['delta6']),n(z['terminal_items']),z['win'],z['lose'],n(z['local_net'])]
             for z in read('point_groups') if z['mode']=='unique_writes' and z['axis'] in AXES))
    (out/'第二十四轮结果表.md').write_text('\n'.join(lines))


if __name__=='__main__':
    render()
