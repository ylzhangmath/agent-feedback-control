from unittest import TestCase
import json
import csv
from io import StringIO
from observe import Observer
import run
from projects import inputs, encode


def event(i, **kwargs):
    x = dict(
        seq=i,
        goal="contract",
        objects={},
        facts=["same"],
        complete=True,
        pending=False,
        present=False,
        block="",
        version="v1",
        action="look",
        check="",
        capacity=dict(time=100),
        budget=dict(time=100 - 4 * i),
        reserve=dict(time=4),
    )
    return {**x, **kwargs}


class Prefix(TestCase):
    def test_identity_is_only_a_baseline(self):
        a, b = Observer({}), Observer({})
        for i in range(1, 5):
            x = a.step(event(i))
            y = b.step(event(i, action=str(i)))
            self.assertEqual(x["state"], y["state"])
        self.assertNotEqual(x["baseline"], y["baseline"])
        self.assertEqual(x["state"], "review_strategy")
        for i in range(5, 30):
            self.assertEqual(a.step(event(i, facts=[str(i)]))["state"], "exploration")

    def test_version_and_loss(self):
        a = Observer({})
        a.step(event(1, check="11"))
        self.assertIsNone(a.step(event(2, version="v2"))["checks"])
        self.assertEqual(a.step(event(3, version="v2", check="01"))["losses"], [0])
        self.assertEqual(a.step(event(4))["checks"], "11")
        self.assertIsNone(a.step(event(5, goal="next"))["checks"])

    def test_unknown(self):
        for opts in [dict(complete=False), dict(pending=True), dict(version="")]:
            a = Observer({})
            a.step(event(1, check="11"))
            self.assertEqual(a.step(event(2, **opts))["state"], "unknown")
            self.assertIsNone(a.step(event(3))["checks"])
        self.assertEqual(Observer({}).step(event(2))["state"], "unknown")
        self.assertEqual(
            Observer({}).step(event(1, block="external"))["state"], "blocked"
        )

    def test_stop_gate(self):
        a = Observer({})
        for i in range(1, 4):
            s = a.step(event(i, check="11", present=True))
        self.assertEqual(s["state"], "review_stop")
        self.assertEqual(a.step(event(4, objects={"x": "v2"}))["state"], "changed")
        self.assertTrue(a.step(event(5, budget={"time": 2}))["low"])

    def test_public_data(self):
        self.assertEqual(len(set(run.ORDER)), 24)
        for name in run.ORDER:
            c = run.CASES[name]
            for i in range(5):
                data, d, r = c.example(i)
                restored = {}
                for p, v in inputs(c, data).items():
                    key, fmt = p.split("/")[1].split(".")
                    if fmt == "csv":
                        restored[key] = [
                            [json.loads(x) for x in row]
                            for row in csv.reader(StringIO(v))
                        ]
                    elif fmt == "jsonl":
                        restored[key] = list(map(json.loads, v.splitlines()))
                    else:
                        restored[key] = json.loads(v)
                self.assertEqual(encode(restored), encode(data))
        self.assertFalse(
            any(
                x.get("id") == "repeat-tool-reminder" and x.get("disabled")
                for x in run.native()
            )
        )

    def test_cap(self):
        self.assertEqual(run.cost(dict(run.CAP, cached=0)), 10**9)
        for b in [dict(requests=0), dict(input=20), dict(seconds=0), dict(output=0)]:
            with self.assertRaises(ValueError):
                run.reserve(b"abc", 2, {**run.CAP, **b})
