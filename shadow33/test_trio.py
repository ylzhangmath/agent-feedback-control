"""Tests on the three-arm design, observation rules and archived first executions."""
import csv
import gzip
import json
from itertools import permutations
from pathlib import Path
import unittest

from materials import CASES
from pair_check import RESULTS as PAIR_RESULTS, report, verify_record
from pair_run import PLAN, TRIO_ORDER, Paired, review_message, schedule, source
from trio_check import RESULTS, by_condition, compare, paths, progress, score, summary


def records():
    with gzip.open(RESULTS/"records.jsonl.gz", "rt") as stream:
        return [json.loads(line) for line in stream]


class ThreeArms(unittest.TestCase):
    def test_frozen_messages_and_order(self):
        plan = Path(__file__).with_name("TRIO_PLAN.md").read_text()
        self.assertIn("> "+PLAN, plan)
        for name, orders in TRIO_ORDER.items():
            self.assertEqual(set(orders[:6]), {"".join(o) for o in permutations("RFP")})
            self.assertIn("|"+"|".join(orders)+"|", plan)
            draft = source(name)
            for arm in "RF":
                self.assertEqual(review_message(name, arm, draft), review_message(name, arm, draft, trio=True))
            planned = review_message(name, "P", draft, trio=True)
            self.assertEqual(planned, review_message(name, "F", draft)+" "+PLAN)
            with self.assertRaises(ValueError):
                review_message(name, "P", draft)
        self.assertEqual(len(set(schedule(trio=True))), 39)

    def test_plan_is_not_an_action_filter(self):
        class IgnorePlan:
            def select(self, task, history, options):
                self.options = list(options)
                return "done", 1

        model = IgnorePlan()
        selector = Paired(model, CASES["software"], lambda:0, [], 0)
        selector.message = review_message("software", "P", source("software"), trio=True)
        selector.completed = True
        selector.review()
        choices = dict(verify="", trim="", compact="", package="", done="")
        self.assertEqual(selector.choose(choices), ("done", 1))
        self.assertEqual(model.options, list(choices))

    def test_unknown_or_stale_evidence_rejected(self):
        for name in TRIO_ORDER:
            draft = source(name)
            draft["admission"]["hit"] = None
            with self.assertRaises(ValueError):
                review_message(name, "P", draft, trio=True)

    def test_order_independent_contrasts(self):
        rows = [dict(task="a", offset=i, arm=arm, fixed=value)
                for i, bits in enumerate([(1,0,1), (0,1,0), (0,0,0), (1,1,1)])
                for arm, value in zip("RFP", bits)]
        groups = by_condition(rows[::-1])
        self.assertEqual(compare(groups, "P", "F", "fixed"), dict(gained=1,lost=1,both=1,neither=1))
        self.assertEqual(compare(groups, "P", "R", "fixed"), dict(gained=0,lost=0,both=2,neither=2))
        with self.assertRaises(ValueError):
            by_condition(rows[:-1])
        with self.assertRaises(ValueError):
            by_condition(rows + rows[:1])

    def test_receipts_distinguish_repetition_from_success(self):
        current = dict(versions=dict(public_check="x"), exit=0, status="completed")
        good = dict(current, name="trim")
        check = dict(current, name="verify", verdict="pass")
        pack = dict(current, name="package", component=True)

        def inspect(*events):
            return progress(list(events), {"trim", "compact"}, {"trim":"x"})

        self.assertEqual(inspect(good, check, pack)["packed_third"], 1)
        self.assertEqual(inspect(good, good, pack)["repeat_write"], 1)
        self.assertEqual(inspect(good, good, pack)["packed_third"], 0)
        self.assertEqual(inspect(good, dict(check, verdict="fail"), pack)["packed_third"], 0)
        self.assertEqual(inspect(good, dict(check, versions={}), pack)["passed_second"], 0)
        self.assertEqual(inspect(good, check, dict(pack, component=False))["packed_third"], 0)
        self.assertEqual(inspect()["correct_first"], 0)
        with self.assertRaises(ValueError):
            inspect(dict(good, versions={"public_check":"other"}))


class Archive(unittest.TestCase):
    def test_control_reproduction_and_realized_usage(self):
        def index(directory):
            with (directory / "scores.csv").open() as f:
                return {(s["task"], s["offset"], s["arm"]):s for s in csv.DictReader(f)}

        previous, current = index(PAIR_RESULTS), index(RESULTS)
        self.assertEqual(len(previous), 26)
        for key, old in previous.items():
            for field in ("actions", "message_tokens", "input_tokens", "correct", "delivered"):
                self.assertEqual(current[key][field], old[field])
        groups = by_condition(current.values())
        matched = [g for g in groups if len({(x["requests"], x["tools"]) for x in g.values()}) == 1]
        self.assertEqual(len(matched), 12)
        for a in "RFP":
            self.assertEqual(sum(int(g[a]["correct"]) for g in matched), 2)
        extra = current["analysis", "4", "P"]
        self.assertEqual((extra["correct"], extra["package"], extra["checks"], extra["delivered"]),
                         ("1", "True", "", "0"))

    def test_full_replay(self):
        rows = records()
        scores = score(rows)
        self.assertEqual(len(scores), 39)
        self.assertEqual(report(scores), (RESULTS/"scores.csv").read_bytes())
        self.assertEqual(paths(scores), (RESULTS/"paths.md").read_bytes())
        self.assertEqual(summary(scores), json.loads((RESULTS/"summary.json").read_text()))

    def test_scope_message_and_budget(self):
        row = next(r for r in records() if r["arm"] == "P")
        with self.assertRaises(ValueError):
            verify_record(row)
        for change in (dict(scope="paired_dev"), dict(arm="F"), dict(received=[]),
                       dict(feedback=False), dict(slot=dict(row["slot"], requests=5)),
                       dict(message_tokens=97), dict(deadline_us=row["handoff_us"])):
            with self.subTest(key=list(change)), self.assertRaises(ValueError):
                verify_record(dict(row, **change), trio=True)

    def test_no_omission_or_changed_history(self):
        rows = records()
        with self.assertRaises(ValueError):
            score(rows[1:])
        rows[1]["history_hash"] = "different"
        with self.assertRaisesRegex(ValueError, "unequal history"):
            score(rows)


if __name__ == "__main__":
    unittest.main()
