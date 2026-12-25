"""Replay and adversarial boundary cases. No inference or App Server required."""
import json
from pathlib import Path
import queue
import unittest

from materials import CASES
from observer import replay
from window_check import (DEADLINE, LATEST, ROUTE, RUNS, audit, close_at, local_clearance,
                          prebook, reserve, sufficient, timing)
from window_run import Limited, Passive


def record(run):
    return json.loads((Path(__file__).parent / "window" / (run+".json")).read_text())


class Boundary(unittest.TestCase):
    def test_strict_deadline_and_unknown(self):
        hit = dict(done_us=3)
        self.assertEqual(timing(hit, 10, 11+ROUTE), "reserved")
        self.assertEqual(timing(hit, 10, 10+ROUTE), "too_late")
        self.assertEqual(timing(hit, 10, 9+ROUTE), "too_late")
        for args in [(None, 10, LATEST), (hit, None, 100), (hit, 10, None), (hit, 2, LATEST)]:
            self.assertEqual(timing(*args), "unknown")
        self.assertEqual(close_at(LATEST-5), LATEST)
        self.assertEqual(timing(hit, LATEST-4, LATEST), "too_late")

    def test_each_dimension_required(self):
        self.assertTrue(sufficient(prebook()))
        for k, n in prebook().items():
            budget = prebook()
            del budget[k]
            self.assertFalse(sufficient(budget))
            for bad in (None, n-1, "unlimited"):
                self.assertFalse(sufficient(dict(budget, **{k:bad})))

    def test_cannot_borrow_or_start_early(self):
        class Pick:
            def select(self, task, history, choices):
                return next(iter(choices)), 3

        session = Limited(Pick(), CASES["software"], lambda: 0)
        with self.assertRaises(ValueError):
            session.review()
        session.calls = [{}]*7
        menu = dict(verify="", done="")
        self.assertEqual(session.choose(menu)[0], "done")
        session.calls.append({})
        with self.assertRaises(ValueError):
            session.choose(menu)
        session.completed = True
        session.review()
        self.assertEqual(session.choose(menu)[0], "verify")
        session.calls.extend([{}]*3)
        self.assertEqual(session.choose(menu)[0], "done")
        session.calls.append({})
        with self.assertRaises(ValueError):
            session.choose(menu)

    def test_provider_stops_before_inference(self):
        session = Limited(None, CASES["software"], lambda: LATEST)
        with self.assertRaisesRegex(ValueError, "expired"):
            session.respond({})
        self.assertFalse(session.calls)

    def test_queue_overflow_exits_observation(self):
        worker = Passive.__new__(Passive)
        worker.inbox = queue.Queue(maxsize=1)
        worker.dropped = False
        worker.offer(1, "event", {})
        worker.offer(2, "overflow", {})
        self.assertTrue(worker.dropped)
        self.assertEqual(worker.inbox.get_nowait()[0], 1)
        worker.offer(3, "late", {})
        self.assertTrue(worker.inbox.empty())

    def test_prefix_only_and_invalidation(self):
        draft = record("software")["turns"][0]
        events, hits = draft["watch"]["events"], draft["observations"]
        state, _ = replay(events)
        self.assertEqual(reserve(state, events, hits, True), hits[0])
        self.assertIsNone(reserve(state, events, hits, False))
        self.assertIsNone(reserve(replay(events[:-1])[0], events[:-1], hits, True))
        state.pending[999] = None
        self.assertIsNone(reserve(state, events, hits, True))
        state.pending.clear()
        state.gaps.add("lost")
        self.assertIsNone(reserve(state, events, hits, True))
        events[-1]["versions"]["public_check"] = "new"
        self.assertIsNone(reserve(replay(events)[0], events, hits, True))

    def test_no_backdating_after_revert(self):
        draft = record("software")["turns"][0]
        events, hits = draft["watch"]["events"], draft["observations"]
        events[5]["versions"]["public_check"] = "different"
        state, _ = replay(events)
        self.assertIsNone(reserve(state, events, hits[:1], True))

    def test_missing_file_needs_manifest(self):
        draft = record("analysis")["turns"][0]
        events = draft["watch"]["events"]
        hits = draft["observations"]
        self.assertEqual(len(hits), 1)
        events[hits[0]["seq"]-1]["manifest"]["totals.csv"] = "unknown"
        self.assertIsNone(reserve(replay(events)[0], events, hits, True))


class Archive(unittest.TestCase):
    def test_measured_paths(self):
        software, analysis, control = [audit(record(name)) for name in RUNS]
        for row in (software, analysis, control):
            self.assertEqual(row["source"], "delta")
            self.assertLess(row["direct_final_margin_us"], -ROUTE)
            self.assertEqual(row["admission"], "reserved")
            self.assertGreater(row["reserved_margin_us"], 0)
            self.assertLess(row["review_accepted_us"], row["review_tool_us"])
            self.assertLess(row["review_tool_us"], row["handoff_us"])
        self.assertGreater(software["direct_margin_us"], 0)
        self.assertLess(analysis["direct_margin_us"], 0)
        self.assertFalse(software["rechecked_package"] or analysis["rechecked_package"])
        self.assertEqual(control["tests"], [["fail"], ["pass"]])
        self.assertTrue(control["rechecked_package"])

    def test_reject_misbound_or_unreserved_runs(self):
        for key, value in (("same_thread", False), ("external_publish", True),
                           ("feedback", True), ("cutoff_us", 1), ("snapshot_version", "stale"),
                           ("snapshot_manifest", {}), ("slot", dict(prebook(), tools=2))):
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit(dict(record("analysis"), **{key: value}))

    def test_reject_timing_and_input_changes(self):
        for field in ("input_hash", "sent_us", "end_us", "first_text_us"):
            data = record("software")
            data["turns"][1][field] = 0
            with self.subTest(field=field), self.assertRaises(ValueError):
                audit(data)

    def test_reject_unacknowledged_counter_and_replay(self):
        for field in ("usage", "observations", "admission", "dropped"):
            data = record("control")
            draft = data["turns"][0]
            if field == "usage":
                draft["watch"]["usage"]["inputTokens"] += 1
            elif field == "observations":
                draft["observations"].clear()
            elif field == "dropped":
                draft["dropped"] = True
            else:
                draft["admission"]["done_us"] = data["cutoff_us"]
            with self.subTest(field=field), self.assertRaises(ValueError):
                audit(data)

    def test_future_package_cannot_change_admission(self):
        data = record("control")
        first = audit(data)
        data["turns"][1]["package_matches"] = False
        second = audit(data)
        self.assertFalse(second["rechecked_package"])
        self.assertEqual(dict(first, rechecked_package=False, offline_after_end="hold_package"), second)

    def test_local_clearance_waits_for_a_complete_prefix(self):
        data = record("control")
        log = data["turns"][1]["watch"]["events"]
        at = data["handoff_us"]
        for i in range(len(log)+1):
            self.assertEqual(local_clearance(log[:i], True, at, at), "wait")
        ready = log[-1]["done_us"]
        self.assertEqual(local_clearance(log, True, at, ready), "local_checks_pass")
        self.assertEqual(local_clearance(log, True, at, DEADLINE), "hold_deadline")
        self.assertEqual(local_clearance(log, False, at, ready), "hold_package")
        self.assertEqual(local_clearance(log, None, at, ready), "hold_package")
        log[-1]["versions"]["public_check"] = "different"
        self.assertTrue(local_clearance(log, True, at, ready).startswith("hold_"))

    def test_no_release_on_review_failure(self):
        for name, initial in (("software", "wait"), ("analysis", "hold_check")):
            result = audit(record(name))
            self.assertEqual(result["offline_at_intake"], initial)
            self.assertEqual(result["offline_after_end"], "hold_check")


if __name__ == "__main__":
    unittest.main()
