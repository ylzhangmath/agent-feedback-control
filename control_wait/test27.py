"""Small deterministic logic tests on historical templates, never part of the study."""
import unittest
from score27 import *


class Checks(unittest.TestCase):
    def state(self,missing,slack):
        w=a.Workspace('schedule',1,0)
        while len(old.needed(w))>missing:
            w.step(('set',w.focus,0))
        w.t=w.limit-missing-slack
        return w

    def begin(self,w,op,arm):
        i=next(j for j,x in enumerate(w.menu()) if x[0]==op)
        return Trial((w,i,dict(root=root_id(w))),0,arm)

    def test_reopen_costs_two(self):
        for s in range(4):
            w=self.state(6,s)
            d=self.begin(w,'reopen','D')
            h=self.begin(w,'reopen','H')
            self.assertEqual(d.end,s<2)
            self.assertEqual(bool(h.took),s<2)
            self.assertEqual(d.reads,1)
            self.assertEqual(h.reads,int(s>=2))
            if s<2:
                self.assertEqual(d.result()['expired'],[w.t,6,s,'reopen'])

    def test_zero_slack_one_write(self):
        w=self.state(1,0)
        d=self.begin(w,'consult','D')
        h=self.begin(w,'consult','H')
        self.assertEqual(d.reads,0)
        self.assertEqual(d.result()['ok'],0)
        self.assertEqual(h.result()['ok'],1)
        self.assertEqual(h.took,[w.t,1,0,1])

    def test_first_later_deviation(self):
        w=self.state(4,3)
        d=self.begin(w,'consult','D')
        for _ in range(2):
            card=d.w.prompt()
            d.step(card,proposal(card)[0])
        self.assertIsNone(d.took)
        i=next(j for j,x in enumerate(d.w.menu()) if x[0]=='consult')
        d.step(d.w.prompt(),i)
        self.assertEqual(d.took,[w.t+3,2,2,0])
        self.assertEqual(d.reads,3)
        i=next(j for j,x in enumerate(d.w.menu()) if x[0]=='consult')
        d.step(d.w.prompt(),i)
        self.assertEqual(d.moves[-1],[i,i])
        self.assertEqual(d.reads,3)

    def test_paid_guard_can_fail(self):
        w=self.state(5,0)
        h=self.begin(w,'consult','H')
        i=next(j for j,x in enumerate(h.w.menu()) if x[0]=='consult')
        h.step(h.w.prompt(),i)
        v=h.result()
        self.assertEqual(v['ok'],0)
        self.assertEqual(v['reads'],0)
        self.assertEqual(v['took'],[w.t,5,0,1])

    def test_self_finish(self):
        w=self.state(1,3)
        d=self.begin(w,'consult','D')
        card=d.w.prompt()
        d.step(card,proposal(card)[0])
        self.assertEqual(d.result()['ok'],1)
        self.assertEqual(d.reads,1)
        self.assertIsNone(d.took)

    def test_bookkeeping(self):
        self.assertAlmostEqual(cp(0,10)[1],1-.025**.1)
        self.assertEqual(select('G',4),'D')
        self.assertEqual(select('K',4),'C')
        self.assertEqual(select('K',3),'I')
        self.assertAlmostEqual(profit(np.array([1,1,3,0])),.97997)


if __name__=='__main__':
    unittest.main()
