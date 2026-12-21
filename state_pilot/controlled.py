"""Finite, deterministic migration worker. No language model, network or shell."""
from dataclasses import dataclass
from itertools import product
from collections import defaultdict
from extract import HERE,dump

OUT=HERE/"results"
ACTIONS=("N","G","S")  # continue, refresh goal, refresh schema
# fixture = incoming field, canonical field, old alias, independently specified expected values
FIXTURES={
    "order": ("oid","order_id","legacy_oid", {"order_id":"42","legacy_oid":"42"}),
    "contact": ("mail","email","legacy_mail", {"email":"alpha@demo.test","legacy_mail":"alpha@demo.test"}),
    "invoice": ("cents","amount_cents","legacy_cents", {"amount_cents":705,"legacy_cents":705}),
}

@dataclass(frozen=True)
class Snapshot:
    case:str
    done:int
    g:int  # remaining uses of the compatibility instruction
    s:int  # remaining uses of the schema map

def history(case,done,g,s,order):
    updates=[("context","G",g),("context","S",s)]
    if order:
        updates.reverse()
    return [("task",case),*(("accepted",i) for i in range(done)),*updates]

def rebuild(log):
    _,case=log[0]
    accepted=set()
    view={}
    for event in log[1:]:
        if event[0]=="accepted":
            accepted.add(event[1])
        if event[0]=="context":
            view[event[1]]=event[2]
    return Snapshot(case,len(accepted),view["G"],view["S"])

def attempt(state,action):
    # One atomic batch. Failed drafts roll back. Every attempt ages context
    # by one use. A refreshed instruction lives for two attempts including now.
    assert action in ACTIONS
    g=2 if action=="G" else state.g
    s=2 if action=="S" else state.s
    source,canonical,alias,gold=FIXTURES[state.case]
    actual=[]
    expected=[]
    for i in range(state.done,8):
        raw={source:next(iter(gold.values())),"row":i}
        out={"row":i,canonical if s else source:raw[source]}
        if g:
            out[alias]=raw[source]
        actual.append(out)
        expected.append({"row":i,**gold})
    ok=actual==expected
    return ok,Snapshot(state.case,8 if ok else state.done,max(0,g-1),max(0,s-1))

def trial(st,seq):
    for n,a in enumerate(seq,1):
        ok,st=attempt(st,a)
        if ok:
            return n
    return 0

def response(st,horizon):
    return tuple(trial(st,seq) for seq in product(ACTIONS,repeat=horizon))

def compact(g,s,h):
    # A proposed minimal code. No need for precise ages once both are visible.
    if g and s:
        return "both"
    if not g and not s:
        return "empty"
    return ("G" if g else "S")+str(min(h,max(g,s)))

def partition_loss(rows,field,target):
    groups=defaultdict(list)
    for r in rows:
        # Condition on task, progress and remaining step budget.
        groups[(r['case'],r['done'],r[field])].append(r)
    bad=[g for g in groups.values() if len({r[target] for r in g})>1]
    return len(groups)//9,len(bad)//9

def run():
    OUT.mkdir(exist_ok=True)
    rows=[]
    for case,done,g,s,order in product(FIXTURES,(2,4,6),range(3),range(3),range(2)):
        st=rebuild(history(case,done,g,s,order))
        assert st==Snapshot(case,done,g,s)
        r=dict(case=case,done=done,g=g,s=s,order=order,base="same",
               count=int(g>0)+int(s>0),visible=compact(g,s,1),aged=compact(g,s,2),
               raw=f"{g}{s}",one="".join(map(str,response(st,1))),
               two="".join(map(str,response(st,2))))
        rows.append(r)
    dump(OUT/"finite_histories.csv",rows)
    stats=[]
    for f in ["base","count","visible","aged","raw"]:
        n,b1=partition_loss(rows,f,"one")
        _,b2=partition_loss(rows,f,"two")
        groups=defaultdict(list)
        for r in rows:
            groups[r["case"],r["done"],r[f]].append(r)
        best=sum(max(sum(int(r["one"][i]) for r in subset) for i in range(3)) for subset in groups.values())
        stats.append(dict(code=f,classes=n,ambiguous_one=b1,ambiguous_two=b2,
                          one_step_best_hits=best,histories=len(rows)))
    dump(OUT/"finite_comparison.csv",stats)
    # Complete output tree. Observed nonterminal feedback has one value, FAIL.
    # Consequently every adaptive policy has one possible failure-only continuation.
    summary=[]
    for g,s in product(range(3),repeat=2):
        st=Snapshot('order',4,g,s)
        summary.append({"goal_life":g,"schema_life":s,"one_code":compact(g,s,1),
                        "two_code":compact(g,s,2),
                        **{''.join(p):trial(st,p) for n in (1,2) for p in product(ACTIONS,repeat=n)}})
    dump(OUT/"finite_responses.csv",summary)
    # Additional check: a common sequence that attains each history's best
    # success indicator. Ignore the time-to-pass and refresh cost only here.
    policies=[]
    for n in (1,2):
        seqs=["".join(x) for x in product(ACTIONS,repeat=n)]
        for seq in seqs:
            trial_result=[r[seq] for r in summary]
            policies.append(dict(horizon=n,sequence=seq,
                pass_by_end=sum(t>0 for t in trial_result),
                pass_first=sum(t==1 for t in trial_result),
                total=len(summary),
                optimal_for_all=int(all(bool(r[seq])==any(r[p] for p in seqs) for r in summary))))
    dump(OUT/"finite_policies.csv",policies)
    print("Per fixed (task, progress), distinct response vectors:",
          len({r['one'] for r in rows}),len({r['two'] for r in rows}))
    for s in stats:print(s)
    return rows,stats

if __name__=="__main__":
    run()
