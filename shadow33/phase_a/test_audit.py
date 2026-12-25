"""Archive invariance, rejection and label-isolation checks."""

from copy import deepcopy
import unittest
import analysis
import archive
import audit
import run


@unittest.skipUnless(archive.ARCHIVE.exists(), "archive not yet frozen")
class ArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = archive.load()

    def test_replay(self):
        data = audit.all_runs()
        for name, blob in analysis.tables(data).items():
            target = archive.OUT / name
            if target.exists():
                self.assertEqual(blob, target.read_bytes(), name)

    def test_bad_ledger_and_drift(self):
        for kind, field, value in [
            ("reserve", "receipts", 45),
            ("usage", "input", 10**9),
            ("tool", "version", "0"),
            ("state", "after", 0),
            ("state", "state", {}),
            ("close", "stop", "budget"),
        ]:
            r = deepcopy(self.records[0])
            next(x for x in r["events"] if x["kind"] == kind)[field] = value
            with self.assertRaises(ValueError):
                audit.audit(run.ORDER[0], r)

    def test_future_label_isolation(self):
        r = deepcopy(self.records[0])
        original = audit.audit(run.ORDER[0], r)
        for snapshot in r["grades"].values():
            snapshot["bits"] = {k: not v for k, v in snapshot["bits"].items()}
        modified = audit.audit(run.ORDER[0], r)
        self.assertEqual(original["states"], modified["states"])
        self.assertEqual(analysis.perturb(original), analysis.perturb(modified))
        self.assertNotEqual(original["bits"], modified["bits"])

    def test_d06_exploratory(self):
        a = (1, False)
        b = (2, False)
        self.assertEqual(analysis.period([a, b, a, b]), 2)
        self.assertEqual(analysis.period([a, b, a, (2, True)]), 0)
        self.assertEqual(analysis.period([a, b, a]), 0)
