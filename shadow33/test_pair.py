"""Offline tests for the equal-budget reviews. Never load a model."""
import gzip
import json
from pathlib import Path
import tempfile
import unittest

from materials import CASES
from observer import digest
from pair_check import RESULTS, exact_totals, grade, opportunities, report, verify, verify_record
from pair_run import FACTS, MESSAGE_CAP, Paired, review_message, rotated, schedule, source
from window_check import audit


def records():
    with gzip.open(RESULTS / "records.jsonl.gz", "rt") as stream:
        return [json.loads(line) for line in stream]


class Design(unittest.TestCase):
    def test_only_the_factual_sentence_changes(self):
        for name in ("software", "analysis"):
            draft = source(name)
            ordinary = review_message(name, "R", draft)
            feedback = review_message(name, "F", draft)
            claim = draft["admission"]["hit"]["claim"]
            self.assertEqual(FACTS[claim]+" "+ordinary, feedback)
            self.assertNotIn(CASES[name]["target"], ordinary)
            self.assertIn(CASES[name]["target"], feedback)
            self.assertNotIn("project.py", feedback)

    def test_no_unsupported_feedback(self):
        draft = source("analysis")
        draft["admission"]["status"] = "too_late"
        with self.assertRaises(ValueError):
            review_message("analysis", "F", draft)
        other = source("software")
        with self.assertRaises(ValueError):
            review_message("analysis", "F", other)

    def test_rotation_and_replay(self):
        for size in (6, 7):
            menu = list(range(size))
            self.assertEqual([rotated(menu, i)[0] for i in menu], menu)
        s = Paired(None, CASES["software"], lambda:0, ["verify"], 0)
        self.assertEqual(s.choose({"verify":"check"}), ("verify", 0))
        with self.assertRaises(ValueError):
            s.choose({"done":"end"})
        text = "Wall time: 0.1 seconds\nRan 2 tests in 0.235s\nFAIL: test_dash"
        self.assertEqual(s.tool_text(text), "Ran 2 tests\nFAIL: test_dash")

    def test_message_must_reach_selector(self):
        s = Paired(None, CASES["software"], lambda:0, [], 0)
        s.stage = 1
        with self.assertRaisesRegex(ValueError, "user input"):
            s.respond({"input":[]})
        with self.assertRaisesRegex(ValueError, "selector input"):
            s.choose({"done":"end"})

    def test_region_level_not_total_only(self):
        source_data = CASES["analysis"]["source"]["rows.csv"]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.csv"
            for rows in ("n,0\ns,13\nw,0", "n,1\ns,12", "n,1\ns,12\nw,0\nw,0",
                         "n,1\ns,12\nw,bad", "n,3\ns,12\nw,0"):
                path.write_text("region,units\n"+rows)
                self.assertFalse(exact_totals(source_data, path))
            path.write_text("region,units\nw,0\ns,12\nn,1\n")
            self.assertTrue(exact_totals(source_data, path))

    def test_no_commands_from_archives(self):
        with self.assertRaisesRegex(ValueError, "unapproved"):
            grade("software", "arbitrary", "fake", "fake")


class Results(unittest.TestCase):
    def test_post_hoc_witnesses(self):
        self.assertEqual(dict(opportunities(records())), dict(no_correct_first_write=23,
                         correct_first_write=3, repeated_correct_write=3))

    def test_all_scores_recompute(self):
        rows = records()
        self.assertEqual(len(rows), 26)
        self.assertEqual(len(set(schedule())), len(rows))
        self.assertEqual(report(verify(rows)), (RESULTS/"scores.csv").read_bytes())

    def test_old_audit_rejects_new_arms(self):
        for row in records()[:2]:
            with self.assertRaisesRegex(ValueError, "wrong scope"):
                audit(row)

    def test_unequal_or_reordered(self):
        rows = records()
        with self.assertRaisesRegex(ValueError, "missing"):
            verify(rows[:-1])
        rows[1]["history_hash"] = digest("other history")
        with self.assertRaisesRegex(ValueError, "unequal"):
            verify(rows)

    def test_budget_feedback_and_version_tampering(self):
        original = records()[1]
        for change in (dict(received=[]), dict(arm="R"), dict(deadline_us=original["handoff_us"]),
                       dict(slot=dict(original["slot"], tools=4)), dict(message_tokens=MESSAGE_CAP+1),
                       dict(menus=[]), dict(final_version="stale"), dict(target_hash="other")):
            with self.subTest(key=list(change)), self.assertRaises(ValueError):
                verify_record(dict(original, **change))


if __name__ == "__main__":
    unittest.main()
