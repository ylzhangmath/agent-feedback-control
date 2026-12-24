"""Condense predeclared comparisons without selecting a winning configuration."""
from roots25 import *

CN=dict(now='首信号',rule='余量规则点',last='零松弛',distinct='不同检查点')
LABELS={'continue':'保持原策略','write':'立即替换','wait':'等待一步','slack_rule':'余量阈值',
        'risk_rule':'预警阈值','simple':'进度预算','room':'加缺口与余量','actor':'加动作',
        'history':'再加历史','risk':'进度预算加风险','full':'完整输入',
        'no_room':'去缺口余量','no_actor':'去动作组','no_history':'去历史','no_risk':'去风险','no_logits':'去模型分数'}


def render(out=ROOT):
    lines=['# 干预价值与识别范围速查','',
           '每行在同一入口比较。各入口重叠，禁止把数目相加作为新任务数。所有增益用一次全部终验通过的价值为单位。','']
    def table(title,note,cols,rows):
        lines.extend(['## '+title,'',note,'','|'+'|'.join(cols.split())+'|',
                       '|'+'|'.join(['---']*len(cols.split()))+'|'])
        lines.extend('|'+('|'.join(map(str,row)))+'|' for row in rows)
        lines.append('')
    def read(key):
        return list(r.read(OUT/(key+'.csv')))
    def num(x):
        return '—' if x=='' else f'{float(x):.5f}'
    def band(z,a='lo',b='hi'):
        return '['+num(z[a])+', '+num(z[b])+']'
    chosen=[z for z in read('identification') if z['axis']=='all']
    table('可识别性','继续表示至多落后 .01。可改善含已证有收益但尚不能定时机的检查点。均值按入口中的根等权。',
          '入口 点 题 完整求和 立即 等待 继续 未知 可改善 两半一致率',
          ([CN[z['group']],*[z[k] for k in ('n','tasks','exact','I','W','C','U','positive')],num(z['agree'])] for z in chosen))
    table('采样估计和计算界','每点 12 个采样分位。计算界条件于模拟器，不能当作跨题置信区间。',
          '入口 对比 配对增益 均值计算界',
          ([CN[z['group']],k,num(z[k]),band(z,k+'_lo',k+'_hi')] for z in chosen for k in ('IC','WC','IW')))
    table('按任务留出的预测增量','组合 A 相对 B 的双目标平均均方误差下降，正数有利于 A。仅首信号完整输入对进度预算为主比较。',
          '入口 A B 下降 配对区间',
          ([CN[z['group']],LABELS[z['a']],LABELS[z['b']],num(z['delta']),band(z)] for z in read('effects')
            if z['scheme']=='fold' and z['target']=='mean'))
    for scheme,title in [('fold','按任务留出'),('kind','按工作区留出')]:
        table(title+'的策略差','增益相对保持原策略。未知回退到继续，实付按替换是否发生。预警与学习读出另扣 .00002。',
              '入口 策略 立即 等待 继续 未知 实付率 成功率 平均净增益 题级95%区间',
              ([CN[z['group']],LABELS[z['model']],*[z[k] for k in ('I','W','C','U')],num(z['paid']),
                num(z['success']),num(z['gain']),band(z)] for z in read('policies') if z['scheme']==scheme
               and z['model'] in ('continue','write','wait','slack_rule','risk_rule','simple','room','full')))
    (out/'第二十五轮结果表.md').write_text('\n'.join(lines))


if __name__=='__main__':
    render()
