
"""Adjudication ledger. Preserve v1 provenance, distinguish measurements and design decisions."""
import csv
import io
from collections import Counter
import runs as r

BASE=r.REPO/'state_metrics/v1'
TIERS={'C':'通用核心','T':'任务特定','D':'按需诊断','R':'研究暂缓'}
PROOF={
 'M1':'支持｜结构化集合 11143/11143 与产物参照一致。未知分母禁算',
 'M2':'支持｜11143/11143 与四截面来源账一致。含同一步增失',
 'M3':'初证｜A/C 与原 9095 个规则标签一致，B 的检查含 402 个未决。无跨域效用金标',
 'M4':'支持｜B 的 1251 次写对前缀规则全符。C 仅能保守定值',
 'M5':'支持｜B/C 共 3776 个计划截面对规则全符，仅覆盖目标和资格',
 'M6':'初证｜B 的路线资格与记录一致，真实违规阳性为零。配对卡另测',
 'B':'支持｜全部与步数账一致。多资源及未结占用未测',
 'E':'支持｜C 五通道 8640 个点逐字段检查，已判无错、区间无越界。冲突处理仅有接口测试',
 'D01':'初证｜第九轮卡片强验收检出 48/48，弱验收漏 48/48。真实语义未测',
 'D02':'支持｜独立从快照重算 11143 个峰差一致。仅测数值部分',
 'D03':'支持｜2639 次写对前缀规则全符，157 次见证。非意图真值',
 'D04':'支持｜848 次有提案对规则全符，285 次成立。仅限设定成本',
 'D05':'初证｜按步距计时，第二钟 604 个未知。无独立停滞标签',
 'D06':'初证｜253 个结构见证。公开环境另测重复代理，无空转金标',
 'D08':'初证｜软件写入使 1287 条先前阳性状态失效。只测回执代理',
 'D09':'支持｜C 混合通道 1599 个有缺口，按相容解释检查。仅存集合摘要，未归档反例对',
 'D15':'初证｜B/C 数量与填入减通过恒等。A 有投影反例。未验证真实错误链'}
EXTRA=[
 ('遮挡与双模型读卡','5356 个遮挡点中 4017 个只能回答部分问题','M1 与 E 成对输出，M2 保留来源','模型一致率不能代替人工一致性','state_measurement/第十四轮实验报告.md'),
 ('开放请求和工具回执','客服变更类型集合命中 31.29%','分母和身份先验收','变更类型只覆盖部分义务','state_semantics/第十五轮实验报告.md'),
 ('交付与知识记录的分域留出','细分见证双维 0.553，交付单维 0.461','保留组件和前提凭据','专家粗类未稳定超越知识单维','state_dual/第十六轮实验报告.md'),
 ('读取、任务构成匹配及补证','803 条关联读取中 744 条专家正面，相对域匹配差值区间跨零','停用通用无效探索打分','未决保留，不能把无新增当无价值','state_relevance/第十七轮实验报告.md')]


def ledger():
    rows=list(r.read(BASE/'十三轮证据.csv'))
    for z in rows:
        z['原报告']=str((BASE/z['原报告']).resolve().relative_to(r.REPO))
    for i,vals in enumerate(EXTRA,14):
        rows.append(dict(zip(rows[0],(f'H{i:02}',*vals),strict=True)))
    for i,z in enumerate(rows,1):
        assert z['轮次']==f'H{i:02}' and (r.REPO/z['原报告']).is_file()
        z['原报告']='../'+z['原报告']
    assert len(rows)==17
    return rows


def registry():
    pool={x['编号']:x for x in r.read(BASE/'候选指标池.csv')}
    pool['D15']=dict(zip(pool['M1'],['D15','已写组件失配存量','新增','可核对组件的任务','在线',
        'J 个组件的已写标记、当前值、现行目标与比较谓词',
        'W 为已写且当前不符的组件集合。报 W、进入与移出 ID、净增 |W|−|上次 W|。试点仅存两集合。',
        '换版、同事修改、本人交付后均可重算。',
        '不可核对则只给下界及未决。撤回的空组件归入缺项。不能推断独立根因或因果传播。',
        '中','本轮新增','—','H18',''],strict=True))
    with (r.ROOT/'decisions.tsv').open() as f:
        dec=list(csv.DictReader(f,delimiter='\t'))
    assert list(pool)==[x['编号'] for x in dec]
    size={(x['field'],x['part']):x['p95'] for x in r.read(r.ROOT/'cost/fields.csv')}
    avail={x['field']:x for x in r.read(r.OUT/'availability.csv')
            if x['domain']==x['part']==x['phase']=='all'}
    mixed={x['field']:x for x in r.read(r.OUT/'visibility.csv')
        if x['part']=='C' and x['profile']=='mixed' and x['domain']==x['phase']=='all'}
    annot={x['metric']:f"H14 两模型 {100*float(x['agree']):.2f}%（429）"
        for x in r.read(r.REPO/'state_measurement/results/agreement.csv') if x['group']=='all'}
    rows=[]
    for d in dec:
        k=d['编号']
        v=pool[k]
        proof=PROOF.get(k,'假设｜本轮未测完整指标。沿用 v1 方法出处，待独立核验')
        grade,desc=proof.split('｜')
        obs='本轮未逐点实测'
        if k in avail:
            x=avail[k]
            obs=f"已判 {x['known']}/{x['applicable']}，不适用 {x['not_applicable']}"
        if k in mixed:
            x=mixed[k]
            obs+=f"。C 混合 {x['identified']}/{x['n']}"
        if k in ('E','D09'):
            obs='各字段分别可判。C 混合五项同时确定 232/1728'
        stable=('断点重放一致' if k in avail else '未测')
        if k in mixed or k in ('E','D09'):
            stable=('断点重放一致。' if k in avail else '')+'C 有序与重排一致'
        domain={'M3':'有可核组件、准备凭据或明确错误的任务',
                'M4':'有可核步骤、路线或前置条件的任务'}.get(k,v['适用任务'])
        rows.append({'编号':k,'名称':v['名称'],'分层':TIERS[d['层']],'证据':grade,'实测与边界':desc,
           '取舍和依赖':d['取舍和依赖'],'适用任务':domain,'时点':v['时点'],
           '最少输入':v['最少输入'],'计算与输出':v['计算与输出'],'值域':d['值域'],
           '初始化与必要记忆':d['初始化与必要记忆'],'启用与更新':v['启用与更新'],
           '缺失处理与反例':v['缺失处理与反例'],'结构化可观测性':obs,'稳定性':stable,
           '复标一致性':annot.get(k,'本轮未测')+'。独立双人未测',
           '增量成本估计':v['增量成本'],'试点值字节P95_ABC':'/'.join(size[k,p] for p in 'ABC') if k in avail else '未单测',
           '旧分层':v['归类'],'原方法索引':v['外部方法'],'原项目索引':v['项目参照']})
    assert Counter(x['分层'] for x in rows)==dict(zip(TIERS.values(),[6,18,13,9]))
    return rows


def generate(check=False):
    for name,rows in [('指标字典-v2.0-rc1',registry()),('前十七轮证据索引',ledger())]:
        buf=io.StringIO()
        wr=csv.DictWriter(buf,list(rows[0]),lineterminator='\n')
        wr.writeheader()
        wr.writerows(rows)
        path=r.ROOT/(name+'.csv')
        if check:
            assert path.read_bytes()==buf.getvalue().encode()
        else:
            path.write_text(buf.getvalue())
        print(name,len(rows))


if __name__=='__main__':
    generate()
