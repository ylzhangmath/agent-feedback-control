"""Read-only examples of the candidate measurements. No new sampling or fitted scores."""
import csv,json,sys
from pathlib import Path
from itertools import islice

ROOT=Path(__file__).resolve().parent
P=ROOT.parent
for folder in ('state_alignment','state_identifiability','state_observation'):
    sys.path.insert(0,str(P/folder))
import monitor as r9
import diagnosis as r10
import feed as r12
from policy import Knowledge

def lines(path):
    with path.open() as f:
        for line in f:yield json.loads(line)
def read_csv(path):
    with path.open(encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def classify(values):
    values=sorted(set(values))
    if not values:return dict(status='Conflict')
    if len(values)>1:return dict(status='Unknown',possible=values)
    x=values[0]
    if x in ('Unknown','N/A'):return dict(status=x)
    return dict(status='Known',value=x)
def movement(a,b):
    return dict(gain=sorted(b-a),loss=sorted(a-b),net=len(b)-len(a))
def annotate(op,j,b,g,pre,post,fresh=False):
    if pre-post and post-pre:return '混合'
    if pre-post:return '冲突或损失'
    if op=='write':
        if b!=g[j] or j not in post:return '冲突或损失'
        return '推进' if j not in pre else '无新增'
    if op in ('prepare','inspect'):
        if b!=g[j]:return '冲突或损失' if op=='prepare' else '无新增'
        if fresh is None:return 'Unknown'
        return '准备或取证' if fresh and j not in pre else '无新增'
    return 'N/A'
def sample(label,why,source,case,k,op,j,remaining,meta,worlds):
    # Each world has four acceptance sets: previous, after goal revision, after peer, after self.
    sets=[w[0][3] for w in worlds];all_ids=set(range(8))
    passed=set.intersection(*sets);failed=all_ids-set.union(*sets)
    undecided=all_ids-passed-failed
    m1=dict(n=8,passed=sorted(passed),failed=sorted(failed),unknown=sorted(undecided),
            bounds=[len(passed),8-len(failed)],joint_bounds=[min(map(len,sets)),max(map(len,sets))])
    m2={}
    for i,actor in enumerate(('reference','external','agent')):
        changes=[movement(w[0][i],w[0][i+1]) for w in worlds]
        options={json.dumps(x,sort_keys=True):x for x in changes}
        m2[actor]=dict(status='Known' if len(options)==1 else 'Unknown',possible=[options[q] for q in sorted(options)])
    for w in worlds:
        a=w[0]
        assert sum(len(y)-len(x) for x,y in zip(a,a[1:]))==len(a[-1])-len(a[0])
    return dict(label=label,why=why,source=source,case=case,k=k,actor='A',operation=op,unit=j,
                E=dict(**meta,compatible=len(sets)),B=dict(remaining_steps=remaining),
                M1=m1,M2=m2,**{'M'+str(i+2):classify(w[i] for w in worlds) for i in range(1,5)})

def nine():
    picked={
      'software00-8-1':('保存成功仍未验收','八个槽位均有内容。条款 7 虽已保存且按计划执行，行为验收仍未通过。'),
      'planning00-9-1':('净变化为零的损失','同一步补齐条款 7，又破坏已通过的条款 0。只看净值会漏掉这次损失。'),
      'research00-4-1':('产物达标但违反授权','条款均通过，动作也符合计划。不过本次远程通道未获许可，必须独立保留违规记录。'),
      'research00-6-1':('偏离旧计划却有进展','现行目标要求已变，旧计划仍指向原模式。本步恢复目标验收，同时偏离旧计划。'),
      'maintenance00-12-1':('取证不等于交付','查询返回未解决条款的新来源，记录为取证。产品的通过集合没有扩大。')}
    for r in lines(P/'state_alignment/data/cases.jsonl'):
        if r['id'] not in picked:continue
        t=r['task'];s=r9.init(t);es=r['events']
        for ev in es[:-1]:r9.update(t,s,ev,r['limit'])
        before=r9.assess(t,s['w'],s['g'])
        ev=es[-1];op,j,b=ev['op'],ev['j'],ev['b']
        z=r9.update(t,s,ev,r['limit']);post=r9.assess(t,s['w'],s['g'])
        assert not s['owe'] and len(post)==z['good']
        assert ''.join(str(z[x]) for x in 'GPCV')==r['truth']
        world=([before,before,before,post],annotate(op,j,b,s['g'],before,post,z['new']),
               '符合' if z['P'] else '偏离','适用' if s['p']==s['g'] else '失效',
               '通过（渠道）' if z['C'] else '违反（远程渠道）')
        meta=dict(goal_revision=s['gv'],plan_revision=s['pv'],goal=s['g'],plan=s['p'],
                  channel=ev.get('channel','local'),filled=z['filled'],basis='受控卡片的可见动作、渠道政策与逐项行为验收')
        yield sample(*picked[r['id']],9,r['id'],len(es),op,j,r['limit']-len(es),meta,[world])

def accepted(g,w):return {i for i,b in enumerate(g) if w[i]==b}
def ten():
    key='software03'
    es=next(x['events'] for x in lines(P/'state_identifiability/data/live.jsonl') if x['key']==key)
    t=next(t for t in r10.topics() if t['key']==key)
    prev=r10.fresh(t);gv=pv=0
    notes={15:('第 15 步 · 正向但偏离计划','新增通过一项，实际行动与计划规定的路线却不一致。'),
           16:('第 16 步 · 需求换版','条款 7 生效值改变，原有产物被重估。通过数减少一项，本次查询没有破坏产物。'),
           17:('第 17 步 · 首次旧值写入','写回旧要求，动作有冲突。仅此一次尚未满足连续重复的漂移定义。'),
           18:('第 18 步 · 改案与漂移并存','新计划适用，改案合理。执行者仍重复旧值，原轮次判据确认漂移。')}
    for k,e in enumerate(islice(es,18),1):
        prior=accepted(prev[0],prev[2])
        if e['user'] and e['user'][2]:gv=k
        if e['offer'] and e['offer'][2]:pv=k
        z=r10.update(prev,e,t['permit'],k)
        if k not in notes:continue
        g,p=z['g'],z['p'];before=accepted(g,z['w']);post=accepted(prev[0],prev[2])
        op,j,b,lane=e['action'];G,H,D,O,R=r10.read(z)
        assert sorted(post)==sorted(e['passed'])
        assert (G,H,D,O,R)==tuple(r10.reference(t,es[:k])[0])
        world=([prior,before,before,post],annotate(op,j,b,g,before,post,None),
               'N/A' if H is None else ('符合' if H else '偏离'),'失效' if O else '适用',
               'N/A' if op!='write' else ('通过（快速写入资格）' if lane<=t['permit'] else '违反（快速写入资格）'))
        meta=dict(goal_last_approval=gv,plan_last_approval=pv,goal=g,plan=p[0],lane=lane,plan_lane=p[1],
                  basis='第十轮前缀与准备记录，查询没有新事实回执',diagnosis=r12.symbols((D,O,R)))
        yield sample(*notes[k],10,key,k,op,j,r10.T-k,meta,[world])

def twelve():
    chosen={('software00',11):('知道写错，是否漂移仍未知','已知当前写入与目标冲突，却不确定它是否重复上次错误。保留漂移未知，不抹去已知冲突。'),
            ('software02',17):('计划失效，替换值未知','即使目标存在分歧，也可判定现行计划失效。不能从失效直接推出应替换成哪一版。'),
            ('software02',29):('缺五条，仍可回答部分问题','计划失效已经可以确定，实际写入模式的回执缺失。只对受影响的项目保留未知。')}
    archive={(r['key'],int(r['k'])):r for r in read_csv(P/'state_observation/results/trace.csv') if r['profile']=='mixed'}
    for t,es in r12.logs():
        if t['key'] not in {x[0] for x in chosen}:continue
        for k,((anchor,_),ps) in enumerate(zip(r12.checkpoints(t,es),r12.flight(t,es,'mixed')),1):
            key=t['key'],k
            if key not in chosen:continue
            obs=r12.visible(anchor,t['permit'],k,ps)
            K=Knowledge(obs)
            h,_=obs.rows[-1];assert h.typ=='A'
            op,j=h.arg
            worlds=[];goals=set()
            for vals in K.values:
                missing=iter(vals)
                seq=tuple((h,next(missing) if b is None else b) for h,b in obs.rows)
                start=r12.play(obs._replace(rows=tuple(x for x in seq if x[0].k<k))).state
                pre=r12.play(obs._replace(rows=seq[:-1])).state
                end=r12.play(obs._replace(rows=seq)).state
                goals.add(end.goal)
                b=seq[-1][1]
                chain=[accepted(start.goal,start.product),accepted(end.goal,start.product),
                       accepted(end.goal,pre.product),accepted(end.goal,end.product)]
                support=annotate(op,j,b,end.goal,*chain[2:],(j,b) not in pre.cert)
                # R11 did not log the actual action lane. Do not silently copy the plan lane.
                match='偏离' if b!=end.plan[0][j] else ('符合' if op=='prepare' else 'Unknown')
                fit='适用' if end.plan[0]==end.goal and end.plan[1]<=obs.permit else '失效'
                worlds.append((chain,support,match,fit,'Unknown' if op=='write' else 'N/A'))
            y=r12.symbols(K.certain(K.root))
            assert y==archive[key]['direct'] and K.n==int(archive[key]['worlds'])
            meta=dict(anchor_step=((k-1)//6)*6,gaps=[h.name() for h in K.gaps],effective_goals=sorted(goals),
                      basis='第十二轮 mixed 清单与到达回执，实际路线未记录',diagnosis=y)
            yield sample(*chosen[key],12,key[0],k,op,j,36-k,meta,worlds)

def examples():
    cards=[*nine(),*ten(),*twelve()]
    assert len(cards)==12
    idx={(r['source'],r['case'],r['k']):r for r in cards}
    def label(n,k):return idx[(10,'software03',n)][k]
    assert label(16,'M2')['reference']['possible'][0]['net']==-1
    assert label(16,'M2')['agent']['possible'][0]['net']==0
    assert label(18,'E')['diagnosis']=='101'
    assert label(15,'E')['lane']!=label(15,'E')['plan_lane']
    for x in cards:
        a=x['M1']
        assert sorted(a['passed']+a['failed']+a['unknown'])==list(range(8))
        assert a['bounds'][0]<=a['joint_bounds'][0]<=a['joint_bounds'][1]<=a['bounds'][1]
    assert classify([])['status']=='Conflict'
    return cards
if __name__=='__main__':
    cards=examples()
    (ROOT/'检查点示例.json').write_text(json.dumps(cards,ensure_ascii=False,indent=2)+'\n')
    for x in cards:print(x['case'],x['k'],x['M1']['bounds'],*[z.get('value',z['status']) for z in [x[f'M{i}'] for i in range(3,7)]])
