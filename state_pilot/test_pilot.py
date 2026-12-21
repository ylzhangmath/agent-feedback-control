import unittest
from collections import Counter
from itertools import product,combinations
from statistics import mean
from extract import State, classify, mini_events, oh_events, STEPS, COLS
from evaluate import load,split,fit,prob,group,cv,arm_table,read,OUT
from controlled import Snapshot, ACTIONS, FIXTURES, attempt, response, trial, compact, history, rebuild

class Features(unittest.TestCase):
    def test_online_update_and_order(self):
        s=State()
        write=classify("file_editor",{"command":"str_replace"},0)
        test=classify("terminal",{"command":"python -m pytest tests"},0)
        s.observe(test)
        self.assertEqual(s.snapshot()["post_ok"],0)
        s.observe(write)
        s.observe(test)
        self.assertEqual(s.snapshot()["post_ok"],1)
        s.observe(classify("terminal",{"command":"python test_a.py"},2))
        self.assertEqual((s.ok,s.post),(0,1))
        s.observe(write)
        self.assertEqual((s.ok,s.post),(0,0))
        self.assertTrue(s.snapshot()["recent_error"])
        for _ in range(4):
            s.observe(test)
        self.assertFalse(s.snapshot()["recent_error"])
        self.assertTrue(s.snapshot()["repeat4"])
        self.assertEqual(len(s.tail),4)

    def test_ignores_outcome_and_finish(self):
        c={"tools":Counter(),"warnings":Counter()}
        a={"role":"assistant","extra":{"actions":[{"command":"cat x.py"}]}}
        reply={"role":"user","content":"<returncode>0</returncode>"}
        for label in ["passed","failed"]:
            pairs=list(mini_events([a,reply,a,{"role":"exit","content":label}],c))
            self.assertEqual(len(pairs),1)
            self.assertEqual(pairs[0][:3],(0,0,0))
        msg=[{"role":"assistant","tool_calls":[{"id":"a","function":{"name":"finish"}}]},
             {"role":"tool","tool_call_id":"a","content":"secret outcome"}]
        self.assertEqual(list(oh_events(msg,c)),[])

    def test_pairing(self):
        grades,rows=load()
        self.assertEqual(len(grades),916)
        self.assertEqual(len(rows),2502)
        self.assertEqual(len(set((x['source'],x["task"],x["arm"],x["repeat"],x["k"]) for x in rows)),len(rows))
        for r in rows:
            self.assertTrue(r["post_ok"]<=r["post_check"]<=min(r["wrote"],r["checked"]))
        self.assertEqual(len(rows),sum(sum(int(g['observed_pairs'])>=k for k in STEPS[g["source"]]) for g in grades))
        self.assertEqual(sum(r["verdict"]=="resolved" for r in grades),459)

    def test_holdout_cannot_change_own_predictions(self):
        rows=[r for r in load()[1] if r['source']=='openhands' and r['k']==20]
        self.assertEqual(len(rows),296)
        pred=cv(rows)
        fold=pred[0]['fold']
        train=[r for r in rows if split(r["task"])!=fold]
        self.assertAlmostEqual(prob((1,),fit(train,())),mean(r["y"] for r in train))
        altered=cv([{**r,"y":1-r["y"]} if split(r["task"])==fold else r for r in rows])
        for r,s in zip(pred,altered):
            if r['fold']==fold:
                self.assertEqual([r['M'+str(i)] for i in range(4)],[s['M'+str(i)] for i in range(4)])

    def test_selection_is_out_of_repeat(self):
        g,_=load()
        _,d=arm_table(g,1)
        _,e=arm_table([{**r,'verdict':'unresolved'} if r['repeat']=='2' else r for r in g],1)
        self.assertEqual([r["candidates"] for r in d],[r["candidates"] for r in e])
        self.assertFalse(any(r['selected'] for r in e))

class Branches(unittest.TestCase):
    def test_history_and_acceptance(self):
        for case,g,s,n in product(FIXTURES,range(3),range(3),(2,4,6)):
            x=Snapshot(case,n,g,s)
            for order in (0,1):
                self.assertEqual(rebuild(history(case,n,g,s,order)),x)
            for a in ACTIONS:
                ok,z=attempt(x,a)
                self.assertEqual(z.done,8 if ok else n)
                self.assertEqual(ok,(g>0 or a=='G') and (s>0 or a=='S'))

    def test_every_pair_of_states(self):
        states=[Snapshot("order",4,g,s) for g,s in product(range(3),repeat=2)]
        for h,n in [(1,4),(2,6)]:
            self.assertEqual(len({response(x,h) for x in states}),n)
            for x,y in combinations(states,2):
                self.assertEqual(compact(x.g,x.s,h)==compact(y.g,y.s,h),
                                 response(x,h)==response(y,h))
        self.assertTrue(all(trial(x,'GS') for x in states))
        self.assertEqual(trial(Snapshot("order",4,1,0),"NS"),0)
        self.assertEqual(trial(Snapshot("order",4,2,0),"NS"),2)

    def test_recursive_class_transition(self):
        # Equal two-round classes have the same stop or one-round successor for every action.
        seen={}
        for g,s,a in product(range(3),range(3),ACTIONS):
            ok,z=attempt(Snapshot("order",4,g,s),a)
            key=compact(g,s,2),a
            following="stop" if ok else compact(z.g,z.s,1)
            self.assertEqual(seen.setdefault(key,following),following)

if __name__=="__main__":
    unittest.main()
