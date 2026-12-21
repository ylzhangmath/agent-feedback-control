"""Reuse round 7 local executions, public event streams and optional pinned OpenHands log."""
from world import *
import ast
from collections import Counter, defaultdict
sys.path.insert(0,str(ROOT.parent/'state_trajectory'))
from extract import stream,replay
from work import tasks as projects,assess,BASE
def audit():
    assert list(replay('executions'))==list(stream('executions'))
    runs={(w.key,w.run):w for w in projects(False)};counts=defaultdict(Counter)
    for row in loadlines(BASE/'executions.jsonl'):
        w=runs.pop((row['key'],row['run']));c=counts[w.kind];c['tasks']+=1
        for step in row['log']:
            op,j,h=step[5]
            bad=any(w.state[k]!='ok' for k in w.nodes[j][1])
            before=assess(w,w.snapshot());result=w.step(step[5])
            after=assess(w,w.snapshot())
            c['events']+=1;c['writes']+=op=='set'
            c['out_of_order']+=int(op=='set' and bad)
            c['write_conflicts']+=int(op=='set' and result=='conflict')
            c['good_no_milestone']+=int(result=='accepted' and before==after)
            c['lost_milestone']+=int(bool(before-after))
        c['success']+=int(w.finished())
    write(OUT/'replay7.csv',[dict(family=k,**v) for k,v in counts.items()])
    pub=[]
    for name in ('textworld','textworldexpress','alfworld','scienceworld'):
        n=steps=0;agents=set()
        for row in stream(name):
            agents.add(row['agent']);n+=1;steps+=len(row['events'])
        pub.append(dict(family=name,runs=n,steps=steps,models=len(agents),authorized_plan='?'))
    write(OUT/'tales.csv',pub)
def software(path):
    with path.open('rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()=='317294e33d133eca7dbc6cb701a8952191c865f49c1a46c88d06cca61e54c918'
    records=[]
    for idx,r in enumerate(loadlines(path)):
        calls=set();plans=[];n=0
        for m in r['messages']:
            for u in m.get('tool_calls') or []:
                n+=1
                if u['function']['name']=='task_tracker':calls.add(u['id'])
            if m['role']=='tool' and m.get('tool_call_id') in calls:
                obj=m['content']
                if isinstance(obj,str):obj=ast.literal_eval(obj)
                if obj.get('command')=='plan' and not obj.get('is_error') and obj.get('task_list'):
                    plans.append([(a['title'],a['status']) for a in obj['task_list']])
        titles={tuple(t for t,s in p) for p in plans}
        done='?' if not plans else int(all(s=='done' for t,s in plans[-1]))
        records.append(dict(index=idx,issue=sha(r['instance_id'])[:12],calls=n,lists=len(plans),
                        title_sequences=len(titles),last_done=done,resolved=int(r['resolved']),approval='?'))
    write(OUT/'software.csv',records)
if __name__=='__main__':
    audit()
    if len(sys.argv)>1:software(Path(sys.argv[1]))
