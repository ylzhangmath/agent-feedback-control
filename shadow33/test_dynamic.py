"""Closed-loop review tests. No model, remote account or external server needed."""
from copy import deepcopy
import csv
import gzip
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

from dynamic import ORDER, ReceiptBridge, advice
from dynamic_check import RESULTS, audit_steps, evaluate, matched_inputs
from materials import CASES
from pair_run import MESSAGE_CAP, Paired, review_message, schedule, source
from trio_check import RESULTS as TRIO
from window_check import prebook

WRITERS = CASES["software"]["choices"]


def prefix(*actions):
    log = []

    def add(kind, **data):
        n = len(log)+1
        log.append(dict(run="review", seq=n, id=str(n), kind=kind, **data))

    version = {"public_check":"initial"}
    add("goal", required=["public_check"], revision="goal", versions=version)
    add("start")
    for i, (name, outcome) in enumerate(actions, 1):
        meta = dict(name=name, op=i, check="public_check" if name == "verify" else None)
        add("call", versions=version, **meta)
        ok = outcome in ("ok", "pass")
        if name in WRITERS and ok:
            version = {"public_check":name}
        add("result", versions=version, status="completed" if ok else "failed", exit=0 if ok else 1,
            component=ok and name == "package", verdict=outcome if name == "verify" else "unknown", **meta)
    return log


def suggest(*actions):
    return advice(prefix(*actions), WRITERS, len(actions), 3)


WRITE = ("trim", "ok")
PASS = ("verify", "pass")
FAIL = ("verify", "fail")
PACK = ("package", "ok")


class Policy(unittest.TestCase):
    def test_frozen_order_and_messages(self):
        plan = Path(__file__).with_name("DYNAMIC_PLAN.md").read_text()
        self.assertEqual(len(set(schedule(dynamic=True))), 52)
        for name, orders in ORDER.items():
            self.assertIn("|"+"|".join(orders)+"|", plan)
            for order in (*orders, *zip(*orders[:4])):
                self.assertCountEqual(order, "RFPD")
            draft = source(name)
            for a in "RFPD":
                self.assertEqual(review_message(name, a, draft, dynamic=True),
                                 review_message(name, "P" if a == "D" else a, draft, trio=True))
            with self.assertRaises(ValueError):
                review_message(name, "D", draft, trio=True)

    def test_budget_and_evidence(self):
        self.assertEqual(suggest(WRITE), suggest(("compact", "ok")))
        self.assertEqual(suggest(WRITE)["text"], "2 left. Check.\n")
        self.assertEqual(suggest(WRITE, PASS)["advice"], "Package")
        self.assertTrue(suggest(WRITE, PASS)["fits"])
        self.assertEqual(suggest(WRITE, PASS, PACK)["advice"], "Finish")
        self.assertEqual(suggest(WRITE, FAIL)["advice"], "Write")
        self.assertFalse(suggest(WRITE, FAIL)["fits"])
        self.assertEqual(suggest(WRITE, ("verify", "unknown"))["advice"], "Check")
        self.assertEqual(suggest(("trim", "error"))["advice"], "Write")
        self.assertEqual(suggest(FAIL, FAIL, FAIL)["advice"], "Stop")
        self.assertEqual(suggest(PACK)["advice"], "Write")
        self.assertEqual(suggest(WRITE, PACK)["advice"], "Check")
        self.assertFalse(suggest(WRITE, WRITE)["fits"])

    def test_stale_or_incomplete(self):
        for new in (WRITE, ("compact", "ok")):
            self.assertEqual(suggest(WRITE, PASS, new)["need"], "Check")
        log = prefix(WRITE, PASS)
        log[-1]["versions"] = {"public_check":"other"}
        self.assertEqual(advice(log, WRITERS, 2, 3)["advice"], "Check")
        for change in (dict(op=1), dict(seq=9), dict(versions={}), dict(fault="gap")):
            bad = log[:-1]+[dict(log[-1], **change)]
            with self.assertRaises(ValueError):
                advice(bad, WRITERS, 2, 3)
        for partial in ([], log[:-1], log[:2]+log[3:]):
            with self.assertRaises(ValueError):
                advice(partial, WRITERS, 2, 3)

    def test_next_selector_sees_advice_without_action_filter(self):
        def select(task, history, options):
            seen.append((history, list(options)))
            return "done", 1000

        for enabled in (False, True):
            seen = []
            model = SimpleNamespace(select=select, tok=SimpleNamespace(encode=lambda *a, **k:range(5)),
                                    last_input_hash="a"*64)
            session = Paired(model, CASES["software"], lambda:10, [], 0)
            session.completed = True
            session.review()
            session.bridge = ReceiptBridge(enabled, WRITERS, prebook(), 80, MESSAGE_CAP)
            options = dict(trim="", compact="", verify="", package="", done="")
            session.choose(options)
            session.calls.append({"action":"trim"})
            session.bridge.inbox.put_nowait(prefix(WRITE))
            session.history += "trim => ok\n"
            self.assertEqual(session.choose(options)[0], "done")
            self.assertEqual(seen[1][1], list(options))
            self.assertEqual(seen[1][0].endswith("trim => ok\n2 left. Check.\n"), enabled)
            self.assertEqual(session.bridge.tokens, 85 if enabled else 80)

    def test_late_wrong_or_over_budget_receipt(self):
        for deadline, action, initial in ((5,"trim",80), (100,"compact",80), (100,"trim",92)):
            session = SimpleNamespace(calls=[], base=0, deadline=100, clock=lambda:5, history="",
                                      model=SimpleNamespace(tok=SimpleNamespace(encode=lambda *a, **k:range(5))))
            bridge = ReceiptBridge(True, WRITERS, prebook(), initial, MESSAGE_CAP)
            bridge.before(session)
            session.calls.append({"action":action})
            session.deadline = deadline
            bridge.inbox.put_nowait(prefix(WRITE))
            with self.assertRaises(ValueError):
                bridge.before(session)
            self.assertEqual(session.history, "")


class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with gzip.open(RESULTS/"records.jsonl.gz", "rt") as f:
            cls.rows = [json.loads(line) for line in f]

    def test_replay_and_uptake(self):
        totals, files = evaluate(self.rows)
        for name, content in files.items():
            self.assertEqual(content, (RESULTS/name).read_bytes())
        d = totals["all"]["totals"]["D"]
        self.assertEqual(d["updates"], d["tools"])
        self.assertEqual(d["free"], sum(min(2,len(audit_steps(r))) for r in self.rows))
        self.assertEqual(d["advice_tokens"], d["message_tokens"]+5*d["updates"])
        with self.assertRaises(ValueError):
            evaluate(self.rows[1:])

    def test_timing_cost_and_hint_tampering(self):
        d, p = self.rows[:2]
        for change in (dict(note=None), dict(ready_us=0), dict(selected_us=d["handoff_us"]),
                       dict(seq=99), dict(tokens=4), dict(note=dict(d["steps"][1]["note"], left=1))):
            row = deepcopy(d)
            row["steps"][1].update(change)
            with self.assertRaises(ValueError):
                audit_steps(row)
        for row in (dict(d, advice_tokens=97), dict(d, steps=d["steps"][:-1]), dict(p, steps=d["steps"])):
            with self.assertRaises(ValueError):
                audit_steps(row)
        row = deepcopy(d)
        row["steps"][0]["input_hash"] = "0"*64
        with self.assertRaises(ValueError):
            matched_inputs(p, row)

    def test_fresh_controls(self):
        def index(folder):
            with (folder/"scores.csv").open() as f:
                return {(s["task"],s["offset"],s["arm"]):s for s in csv.DictReader(f)}

        old, fresh = index(TRIO), index(RESULTS)
        self.assertEqual((len(old),len(fresh)), (39,52))
        for key in old:
            for field in ("actions", "correct", "delivered", "message_tokens", "input_tokens"):
                self.assertEqual(old[key][field], fresh[key][field], (key,field))


if __name__ == "__main__":
    unittest.main()
