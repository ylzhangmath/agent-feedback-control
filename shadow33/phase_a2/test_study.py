"""A-specific regression assertions and isolation checks, not classifier inputs."""

import unittest
from adapter import all_runs, observe
from study import build, export, predict
from core import UNKNOWN


class Archive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = all_runs()
        cls.results = build()

    def test_reproduce_every_file(self):
        export(self.results)
        a = self.results["audit"]
        self.assertEqual((a["legacy"]["runs"], a["legacy"]["points"]), (208, 11143))
        self.assertEqual(
            (a["legacy"]["joint_unknown"], a["legacy"]["cycles"]), (604, 253)
        )
        self.assertEqual(a["changed"], dict(gain=54, flat=15, loss=14))
        self.assertTrue(a["baseline_tasks_match"])
        self.assertEqual(a["frozen_first_spent"], [0.066667])

    def test_negative_controls(self):
        stats = {x["mode"]: x for x in self.results["probes"]}
        for k in ("base", "requests", "constant", "no_checks"):
            self.assertEqual((stats[k]["S0"], stats[k]["S1"]), (82, 86))
        self.assertEqual(stats["requests"]["frozen_changed"], 0)
        self.assertEqual((stats["dynamic"]["S0"], stats["dynamic"]["S1"]), (82, 0))
        self.assertEqual(
            (stats["base"]["stop"], stats["no_checks"]["strategy"]), (41, 86)
        )
        for k in ("missing", "no_checks"):
            self.assertEqual(stats[k]["S5_known"], 0)
        for r in self.runs:
            ref = predict(r)
            for mode in ("rename", "split", "constant", "dynamic", "no_hash"):
                for a, b in zip(ref, predict(r, mode), strict=True):
                    # Compare every A2 field except the deliberately renamed snapshot.
                    exclude = {
                        "snapshot",
                        "S0",
                        "S1",
                        "frozen",
                        "frozen_spent",
                        "public",
                    }
                    self.assertEqual(
                        {k: v for k, v in a.items() if k not in exclude},
                        {k: v for k, v in b.items() if k not in exclude},
                    )
            for x in predict(r, "lag"):
                if x["ignored"] and x["unknown"]:
                    self.assertEqual(x["S5"], UNKNOWN)

    def test_every_prefix_and_inverted_grades(self):
        for r in self.runs:
            base = predict(r)
            inverse = [{k: not v for k, v in q.items()} for q in r["bits"]]
            self.assertEqual(
                base,
                predict(
                    dict(
                        r,
                        bits=inverse,
                        stop="hidden",
                        name=None,
                        group=None,
                        calls=[],
                        states=[],
                        missing=None,
                        tools=r["tools"][:1],
                    )
                ),
            )
            for i in range(1, len(base) + 1):
                self.assertEqual(
                    base[:i], observe(r["tools"][0]["objects"], r["events"][:i])
                )

    def test_no_unjustified_decision(self):
        points = self.results["points"]
        self.assertEqual(len(points), 265)
        for p in points:
            self.assertEqual((p["window"], p["strict"]), (UNKNOWN, UNKNOWN))
            self.assertNotEqual(p["ready"], "yes")
            if p["S5"] == "Y":
                self.assertIn(p["direction"], ("materials", "failed"))
                self.assertEqual((p["issue"], p["block"], p["reserve"]), ("", "", True))
            if p["issue"] or p["block"]:
                self.assertEqual(p["S5"], UNKNOWN)
        self.assertEqual(
            sum(
                x["first_early_risk"] or 0
                for x in self.results["tasks"]
                if x["layer"] == "simple"
            ),
            4,
        )
        for layer in range(6):
            tasks = [x for x in self.results["tasks"] if x["layer"] == f"S{layer}"]
            self.assertEqual(len({x["task"] for x in tasks}), 24)
            self.assertEqual(sum(x["points"] for x in tasks), 265)


if __name__ == "__main__":
    unittest.main()
