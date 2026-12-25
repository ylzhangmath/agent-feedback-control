"""Offline regression tests: no inference, no shell execution and no network access."""
from copy import deepcopy
import gzip
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import run
from audit import OUT, analyze, read_first, reference_lengths, verify
from cases import BRIEFS, files
from control import (INPUT, OUTPUT, REQUESTS, advice, charge, classify, prompt, reserve,
                     snapshot, update)
from judge import challenges, matches, read
from transport import compact, decode, patch as overlay


class Setup(unittest.TestCase):
    def test_no_shared_menu_or_answers(self):
        self.assertEqual(len(BRIEFS),4)
        self.assertEqual(run.schedule(),[(n,a) for n,order in
                         [("outages","CADB"),("cohorts","BDAC")] for a in order])
        for n in BRIEFS:
            self.assertEqual(len(list(challenges(n))),4)
            self.assertFalse({"judge.py","audit.py","control.py","PLAN.md"} & files(n).keys())
            p=[prompt(n,a,"visible error") for a in "ABCD"]
            self.assertNotIn("visible error",p[0])
            self.assertEqual(p[1],p[0]+"\nPublic evidence on this draft from python3 verify.py: visible error")
            self.assertTrue(p[2].startswith(p[1]))
            self.assertEqual(p[2],p[3])
        self.assertTrue({"tool-subagent","web","session-title-llm","llm-retry"} <=
                        {x.get("id") for x in overlay() if x.get("disabled")})

    def test_source_and_parser(self):
        self.assertTrue(matches("position,task\r\n1,core\r\n","build","1,core"))
        self.assertFalse(matches("position,task\n1,core\n1,core","build","1,core"))
        self.assertFalse(matches(None,"build","1,core"))
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/"draft").write_text("ok")
            (p/"link").symlink_to(p/"draft")
            self.assertIsNone(read(p/"link"))
            with self.assertRaises(ValueError):
                snapshot(p,["link"])

    def test_price_and_hard_limits(self):
        self.assertEqual(8*charge(INPUT,OUTPUT),3200000000)
        self.assertEqual(charge(500,10,100),884000)
        self.assertEqual(reserve(b"123",1,0,OUTPUT-5,1),(4355,5))
        for values in ((INPUT-4300,0,1),(0,OUTPUT,1),(0,0,REQUESTS)):
            with self.assertRaisesRegex(ValueError,"budget"):
                reserve(b"123",1,*values)
        for args in ((1,1,2),(0,-1,0),(1.5,0,0)):
            with self.assertRaises(ValueError):
                charge(*args)

    def test_no_fake_receipt(self):
        with self.assertRaises(ValueError):
            decode(b"data: [DONE]\n")
        with self.assertRaises(ValueError):
            decode(b'data: {"model":"deepseek-flash","choices":[{"finish_reason":"stop"}]}\n\n')
        with tempfile.TemporaryFile() as f:
            x=run.Trial(None,"D",run.us(),{},None,f)
            x.log("reserve",dict(input=100,output=30))
            f.seek(0)
            self.assertEqual(json.load(f)["data"]["input"],100)

    def test_mixed_shell_does_not_prove_pass(self):
        self.assertEqual(classify("python3 verify.py && echo OK"),"other")
        before={"report.py":"x","report.csv":"a"}
        after=dict(before,**{"report.py":"y"})
        self.assertEqual(update(before,before,"verify",0,True,"failed"),"checked")
        self.assertEqual(update(before,after,"other",0,True,"checked"),"edited")
        self.assertEqual(update(before,before,"verify",1,True,"checked"),"failed")
        self.assertEqual(update(before,before,"other",0,True,"failed"),"failed")
        for status, expected in (("failed","edit"),("edited","run"),("unconfirmed","verify"),
                                 ("checked","review")):
            self.assertEqual(advice(status,0,2,3,100,8000,500)[0],expected)
            self.assertEqual(advice(status,0,2,0,100,8000,500)[0],"handoff")


class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=json.loads(gzip.decompress((OUT/"records.json.gz").read_bytes()))
        cls.base=json.loads((OUT/"baselines.json").read_text())

    def test_archive(self):
        report=analyze(self.rows,self.base)
        for name, data in report.items():
            self.assertEqual(data,(OUT/name).read_bytes())
        summary=json.loads(report["summary.json"])
        self.assertEqual(summary["requests"],34)
        self.assertEqual(summary["tools"],30)
        self.assertEqual(summary["upper_nano"]-summary["peak_nano"],400000000)
        self.assertEqual(summary["contrasts"]["D-B"]["corrected"]["unknown"],1)
        self.assertEqual(summary["contrasts"]["D-A"]["corrected"]["loss"],1)
        self.assertEqual(summary["contrasts"]["D-C"]["delivered"]["tie"],2)
        self.assertEqual(reference_lengths()["repositories"],10)
        with self.assertRaises(ValueError):
            analyze(self.rows[1:],self.base)

    def test_grade_is_not_handoff(self):
        scores=[verify(r,self.base[r["task"]])[0] for r in self.rows]
        self.assertEqual([(s["corrected"],s["delivered"],s["points"]) for s in scores[4:]],
                         [(None,0,None),(0,0,0),(1,0,6),(0,0,0)])
        self.assertEqual([s["tools"] for s in scores[5:]], [4,12,4])

    def test_tamper(self):
        for index,target,key,wrong in ((0,"calls","cached",99999),(1,"calls","output",0),
                                      (2,"tools","changes",["report.py"]),(2,"tools","note","run"),
                                      (2,"tools","ready_us",0),(5,"journal","kind","gap")):
            row=deepcopy(self.rows[index])
            row[target][0][key]=wrong
            with self.subTest(index=index,key=key), self.assertRaises(ValueError):
                verify(row,self.base[row["task"]])
        row=deepcopy(self.rows[6])
        row["grade"]["delivered"]=1
        with self.assertRaises(ValueError):
            verify(row,self.base[row["task"]])

    def test_closed_batch_cannot_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            for record in self.rows:
                r=deepcopy(record)
                stem=r["task"]+"-"+r["arm"]
                if log:=r.pop("journal",None):
                    (p/(stem+".journal")).write_bytes(b"".join(compact(x)+b"\n" for x in log))
                (p/(stem+".json")).write_bytes(compact(r))
            self.assertEqual(read_first(p),self.rows)
            with patch("sys.argv",["run.py","--remaining","--live",tmp]), patch.object(run,"probe"), \
                    patch.dict("os.environ",{"DEEPSEEK_API_KEY":"offline"}),patch.object(run,"branch") as branch:
                with self.assertRaisesRegex(ValueError,"batch closed"):
                    run.main()
                branch.assert_not_called()


if __name__=="__main__":
    unittest.main()
