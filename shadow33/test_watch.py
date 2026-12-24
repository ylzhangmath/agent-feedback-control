"""Constructed engineering checks. These are not Agent outcomes."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from materials import CASES, commands, prepare, request
from observer import Ledger, replay, scope, window
from watch import Watch, deliverables, manifest, revision, unittest_verdict

BUDGET = {"permitted": True, "dimensions": [[1, 2, 4], [2, 4, 4]]}


class Logic(unittest.TestCase):
    def setUp(self):
        self.s = Ledger("d")
        self.versions = {"v": "1"}
        self.events = []
        self.send("goal", required=["v"], revision="g")

    def send(self, kind, **kw):
        n = len(self.events)+1
        data = dict(seq=n, id=str(n), run="d", kind=kind, versions=self.versions.copy(), **kw)
        self.events.append(data)
        return self.s.apply(data)

    def check(self, status):
        self.send("call", op=1, check="v")
        return self.send("result", op=1, check="v", verdict=status)

    def handoff(self):
        return self.send("delivery", budget=BUDGET)["views"]

    def test_incremental_memory_only(self):
        self.check("fail")
        self.send("call", op=2)
        result = self.send("result", op=2, component=True, budget=BUDGET)
        self.assertEqual(set(result["views"]), {"P1", "P2"})
        self.assertEqual(result["views"]["P1"]["status"], "unknown")
        self.assertEqual(result["views"]["P2"]["at"], 3)
        views = self.handoff()
        self.assertEqual(views["P0"], views["P1"])
        self.assertEqual(views["P2"]["would_send"], "v")

    def test_current_shared(self):
        self.check("fail")
        self.assertEqual([v["would_send"] for v in self.handoff().values()], ["v"]*3)

    def test_conflict_not_leaked_to_current(self):
        self.check("pass")
        self.check("fail")
        v = self.handoff()
        self.assertEqual(v["P1"]["status"], "counterexample")
        self.assertEqual(v["P2"]["status"], "unknown")

    def test_stale(self):
        self.check("fail")
        self.versions["v"] = "2"
        self.assertEqual({x["status"] for x in self.handoff().values()}, {"unknown"})

    def test_subject_changed_during_check(self):
        self.send("call", op=2, check="v")
        self.versions["v"] = "2"
        result = self.send("result", op=2, check="v", verdict="fail")
        self.assertEqual(result["anchors"], ["after_check"])
        self.assertFalse(self.s.valid)

    def test_change_goal(self):
        self.check("fail")
        self.send("revision", revision="rev", required=[])
        r = self.send("call", op=4)
        self.assertEqual(r["anchors"], ["after_revision"])
        self.assertEqual(self.handoff()["P2"]["status"], "unknown")

    def test_duplicate(self):
        self.check("fail")
        last = self.events[-1]
        self.assertIsNone(self.s.apply(last))
        self.assertFalse(self.s.gaps)
        self.s.apply(dict(last, verdict="pass"))
        self.assertEqual(self.handoff()["P2"]["status"], "unknown")

    def test_missing_and_reordered(self):
        self.check("fail")
        d = self.send("delivery")
        self.assertEqual(d["window"], "unknown")
        self.assertIsNone(d["views"]["P2"]["would_send"])
        for stream in (self.events[:1]+self.events[2:], [self.events[i] for i in (0,2,1,3)]):
            state, decisions = replay(stream)
            self.assertTrue(state.gaps)
            self.assertEqual(decisions[0]["views"]["P2"]["status"], "unknown")

    def test_pending(self):
        self.check("fail")
        self.send("call", op=7)
        self.assertEqual(self.handoff()["P2"]["status"], "unknown")

    def test_recovery_and_future_invariance(self):
        self.check("fail")
        d = self.send("delivery")
        self.versions["v"] = "2"
        self.check("pass")
        self.send("end")
        for i in range(1, len(self.events)+1):
            state, decisions = replay(self.events[:i])
            for event in self.events[i:]:
                r = state.apply(event)
                if r:
                    decisions.append(r)
            self.assertEqual(decisions[0], d)
            self.assertEqual(state.valid, self.s.valid)
            self.assertTrue(state.finished)
        self.assertEqual(d["views"]["P2"]["status"], "counterexample")

    def test_usage_and_limits(self):
        for n in (9,9,11):
            self.send("usage", counts={"inputTokens": n})
        self.assertEqual(self.s.usage["inputTokens"], 11)
        self.send("usage", counts={"inputTokens": 10})
        self.assertIn("usage_reset", self.s.gaps)
        self.assertEqual(window(None), "unknown")
        self.assertEqual(window(BUDGET), "feasible")
        self.assertEqual(window({"permitted": False}), "unavailable")
        self.assertEqual(window(dict(BUDGET, dimensions=[[4,5,3]])), "unavailable")
        self.assertEqual(window(dict(BUDGET, dimensions=[[1,4,2]])), "unknown")

    def test_isolation(self):
        with self.assertRaises(ValueError):
            self.s.apply(dict(self.events[0], run="elsewhere"))
        self.assertEqual(scope("maybe verify", {"v": "verify"}), [])


class Adapter(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "workspace"
        case = CASES["software"]
        prepare(self.root, case)
        self.cmd = commands(case)
        self.w = Watch("dev", "t", self.root, self.cmd, {"public_check": ["sku.py", "test_sku.py"]})
        self.w.start(request(case))
        self.w.accept("turn/started", {"threadId":"t", "turn":{"id":"z"}})

    def item(self, done, **item):
        self.w.accept("item/completed" if done else "item/started",
                      dict(threadId="t", turnId="z", item=item))

    def command(self, op, name):
        item = dict(type="commandExecution", id=op, command=self.cmd[name],
                    cwd=str(self.root), status="inProgress")
        self.item(False, **item)
        finished = subprocess.run([sys.executable, *self.cmd[name].split()[1:]], cwd=self.root,
                                  text=True, capture_output=True, timeout=8)
        item.update(exitCode=finished.returncode, status="failed" if finished.returncode else "completed",
                    aggregatedOutput=finished.stdout+finished.stderr)
        self.item(True, **item)
        self.item(True, **item)

    def test_real_check_and_replay(self):
        self.command(1, "compact")
        self.command(2, "verify")
        self.command(3, "package")
        self.item(True, type="agentMessage", phase="final_answer", text="private")
        self.assertEqual([v["anchors"] for v in self.w.views],
                         [["after_check"], ["component"], ["delivery"]])
        self.assertEqual(self.w.views[-1]["views"]["P2"]["status"], "counterexample")
        self.assertEqual(self.w.views[-1]["views"]["P1"]["status"], "unknown")
        self.assertEqual(replay(self.w.events)[1], self.w.views)
        self.assertFalse(self.w.state.gaps)

    def test_real_repair_invalidation(self):
        self.command(1, "verify")
        self.command(2, "trim")
        self.assertFalse(self.w.state.valid)
        self.command(3, "verify")
        self.assertEqual(self.w.state.valid["public_check"]["verdict"], "pass")

    def test_no_private_content(self):
        for kind in ("reasoning", "plan", "agentMessage"):
            self.item(True, type=kind, text="never_keep", phase="commentary")
        self.w.accept("turn/completed", dict(threadId="t", turn={"id":"z", "status":"completed"}))
        self.assertNotIn("never_keep", json.dumps(self.w.report()))
        self.assertEqual(self.w.views, [])

    def test_nonzero_not_assertion(self):
        self.assertEqual(unittest_verdict({"exitCode": 1, "status": "failed",
                                          "aggregatedOutput": "ModuleNotFoundError"}), "unknown")

    def test_obscured_files(self):
        (self.root / "copy.csv").symlink_to("sku.py")
        with self.assertRaises(OSError):
            revision(self.root, ["copy.csv"])
        with self.assertRaises(ValueError):
            revision(self.root, ["../x"])
        self.assertEqual(manifest(self.root, ["copy.csv"]), {"copy.csv": "unknown"})

    def test_explicit_missing_is_shared(self):
        self.w.accept("host/revision", dict(threadId="t", goal="Deliver report.csv."))
        self.item(True, type="agentMessage", phase="final_answer")
        self.assertEqual([v["claim"] for v in self.w.views[0]["views"].values()],
                         ["missing:report.csv"]*3)

    def test_manifest_limits(self):
        self.assertEqual(deliverables("Produce export.csv showing sales."), ["export.csv"])
        for text in ["If possible deliver notes.md", "Deliver ../a.txt", "Deliver x.csv or x.json",
                     "Produce x.csv showing sales if needed."]:
            self.assertEqual(deliverables(text), [])
        self.assertEqual(manifest(self.root, ["sku.py"]), {"sku.py":"present"})

    def test_wrong_command_fails_closed(self):
        self.item(True, id=1, type="commandExecution", command="false", cwd=str(self.root))
        self.item(True, type="agentMessage", phase="final_answer")
        self.assertEqual(self.w.views[0]["views"]["P2"]["reason"], "incomplete")


if __name__ == "__main__":
    unittest.main()
