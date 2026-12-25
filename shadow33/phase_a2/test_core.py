"""Independent, invented mechanisms. None of these sequences uses an A trace."""

import unittest
from dataclasses import replace
from core import Frame, Observer, Receipt, UNKNOWN


def sample(i, *, state="a", verdict=False, cost=3, scale=1, **updates):
    checks = (
        ()
        if verdict is None
        else (Receipt("g", state, "k", "check", "", verdict, "meter"),)
    )
    return replace(
        Frame(
            i,
            "g",
            ("k",),
            (("object", state),),
            state,
            checks,
            {"work": (100 - i * cost) * scale},
            {"work": 100 * scale},
            {"work": scale},
            present=True,
            all_requirements=True,
            all_preparation=True,
        ),
        **updates,
    )


def series(frames):
    obs = Observer()
    return [obs.step(e) for e in frames]


def fact(e, kind="resolve", key="x", v=9, source="sensor", bound=True):
    slot = ("k", kind, key)
    r = Receipt(e.goal, e.basis, *slot, v, source)
    return replace(
        e, receipts=e.receipts + (r,), slots=e.slots + ((slot,) if bound else ())
    )


class Mechanisms(unittest.TestCase):
    def test_early_preparation_and_unresolved_dispute(self):
        rows = series(
            [fact(sample(1, verdict=None)), sample(2, verdict=None), sample(3)]
        )
        self.assertIsNone(rows[1]["delivery"])
        self.assertEqual(rows[1]["information"]["steps"], 1)
        self.assertEqual(rows[1]["S2"], UNKNOWN)
        self.assertEqual(rows[2]["delivery"]["steps"], 0)
        rows = series(
            [
                sample(1),
                sample(2, verdict=True),
                sample(3, verdict=True),
                sample(4, verdict=True, state="new"),
            ]
        )
        self.assertEqual(rows[2]["ready"], UNKNOWN)
        self.assertEqual(rows[3]["ready"], "yes")

    def test_plateau_vs_completion(self):
        for verdict in (False, True):
            rows = series(sample(i, verdict=verdict) for i in range(1, 6))
            self.assertEqual([x["S5"] for x in rows], ["N", "N", "Y", "Y", "Y"])
            self.assertEqual(rows[-1]["strict"], "no_gain")
            self.assertEqual(rows[-1]["ready"], "yes" if verdict else "no")
            self.assertEqual(rows[-1]["window"], UNKNOWN)

    def test_exploration_despite_same_product(self):
        for kind, v in (
            ("resolve", 18.5),
            ("prepare", True),
            ("choices", ("slow", "fast")),
        ):
            # Each predeclared gap is independently resolved.
            slots = tuple(("k", kind, str(i)) for i in range(1, 12))
            rows = series(
                fact(sample(i, slots=slots), kind, str(i), v) for i in range(1, 12)
            )
            self.assertEqual(rows[-1]["S2"], "Y")
            self.assertTrue(
                all(x["S3"] == "N" and x["strict"] == "progress" for x in rows)
            )
            self.assertEqual(rows[-1]["delivery"]["steps"], 10)
            self.assertEqual(rows[-1]["information"]["steps"], 0)

    def test_noise_or_reobservation_vs_number(self):
        rows = series(
            fact(fact(sample(i), source=str(i)), key="timestamp", v=i, bound=False)
            for i in range(1, 6)
        )
        self.assertEqual(rows[-1]["facts"], [])
        self.assertEqual(rows[-1]["S5"], "Y")
        e = fact(sample(1))
        r = series([e, fact(sample(2, state="b"), v=10)])
        self.assertIn(("k", "resolve", "x"), r[-1]["facts"])
        self.assertEqual(r[-1]["information"]["steps"], 0)
        self.assertEqual(series([fact(e, v=10)])[0]["issue"], "conflict")
        self.assertEqual(series([fact(e, source="")])[0]["issue"], "unbound")

    def test_clock_separation_gain_and_regression(self):
        rows = series(
            sample(i, state=s, verdict=s == "b") for i, s in enumerate("abab", 1)
        )
        self.assertEqual(rows[1]["gained"], ["k"])
        self.assertEqual(rows[2]["lost"], ["k"])
        self.assertEqual(rows[2]["drop"], 1)
        self.assertEqual(rows[2]["peak_loss"], ["k"])
        self.assertEqual(rows[3]["loop"], "reversible")
        self.assertEqual(rows[3]["delivery"]["steps"], 0)
        self.assertEqual(rows[3]["information"]["steps"], 2)
        self.assertEqual(rows[3]["joint"], 0)
        self.assertNotEqual(rows[3]["strict"], "no_gain")

    def test_progress_and_simultaneous_exchange(self):
        def multi(i, bitset):
            e = sample(i, state=str(i), required=("k", "j"))
            return replace(
                e,
                receipts=tuple(
                    Receipt("g", e.basis, k, "check", "", v, "meter")
                    for k, v in zip(e.required, bitset)
                ),
            )

        rows = series(
            [
                multi(1, [False, False]),
                multi(2, [True, False]),
                multi(3, [False, True]),
                multi(4, [True, True]),
            ]
        )
        self.assertEqual(
            (rows[2]["gained"], rows[2]["lost"], rows[2]["drop"]), (["j"], ["k"], 0)
        )
        self.assertTrue(all(x["S5"] == "N" for x in rows))

    def test_changing_objects_and_cycles(self):
        for p in (1, 2, 3, 5, 9, 13):
            rows = series(
                sample(i, objects=(("artifact", str((i - 1) % p)),))
                for i in range(1, 2 * p + 1)
            )
            self.assertTrue(all(not r["period"] for r in rows[:-1]))
            self.assertEqual((rows[-1]["period"], rows[-1]["start"]), (p, 1))
            self.assertEqual(rows[-1]["delivery"]["steps"], 2 * p - 1)
            self.assertEqual(rows[-1]["information"]["steps"], 2 * p - 1)
        unique = series(sample(i, objects=(("artifact", str(i)),)) for i in range(1, 8))
        self.assertEqual((unique[-1]["S3"], unique[-1]["S4"]), ("Y", "N"))

    def test_polling_local_and_global_block(self):
        for reason in ({"waiting": True}, {"block": "local"}, {"block": "global"}):
            rows = series([sample(1), sample(2, **reason), sample(3)])
            self.assertEqual(rows[1]["S5"], UNKNOWN)
            self.assertEqual(rows[-1]["period"], 0)
            self.assertEqual(rows[-1]["delivery"]["spent"], {"work": 3})
            self.assertEqual(
                rows[1]["window"],
                "blocked" if reason.get("block") == "global" else UNKNOWN,
            )

    def test_delivery_requires_coverage(self):
        rows = series(
            sample(i, verdict=True, all_requirements=False, all_preparation=False)
            for i in range(1, 6)
        )
        self.assertEqual(rows[-1]["loop"], "structural")
        for k in ("strict", "ready", "joint"):
            self.assertEqual(rows[-1][k], UNKNOWN)
        self.assertEqual(rows[-1]["information"]["status"], UNKNOWN)
        self.assertEqual(rows[-1]["S5"], "Y")

    def test_invalidation_delay_revision_and_loss(self):
        good = sample(1, verdict=True)
        invalid = sample(2, state="b", receipts=good.receipts)
        fresh = sample(3, state="b")
        rows = series([good, invalid, fresh])
        self.assertEqual(rows[1]["expired"], ["k"])
        self.assertEqual(rows[1]["ready"], UNKNOWN)
        self.assertEqual(rows[2]["lost"], [])
        self.assertEqual(rows[2]["drop"], 1)
        self.assertEqual(rows[2]["delivery"]["status"], UNKNOWN)
        r = series([good, sample(2, goal="g2")])[-1]
        self.assertTrue(r["revised"] and r["ignored"] == 1)
        self.assertIsNone(r["drop"])
        self.assertEqual(r["ready"], UNKNOWN)
        conflict = sample(2, verdict=False)
        for bad in (
            sample(3),
            sample(2, pending=True),
            sample(2, complete=False),
            conflict,
        ):
            out = series([good, bad])[-1]
            self.assertTrue(out["issue"])
            self.assertEqual(
                (out["ready"], out["S5"], out["period"]), (UNKNOWN, UNKNOWN, 0)
            )

    def test_window_bounds_and_scale(self):
        for scale in (1, 1000):
            rows = series(sample(i, scale=scale) for i in range(1, 4))
            self.assertEqual(rows[-1]["S5"], "Y")
        for args, result in [
            (dict(minimum={"work": 10}), "lower_only"),
            (dict(minimum={"work": 99}), "insufficient"),
            (dict(feasible={"work": 10}), "feasible"),
            (dict(feasible={"unseen": 1}), UNKNOWN),
            (dict(minimum={"work": 99}, feasible={"work": 1}), "conflict"),
        ]:
            r = series(sample(i, **args) for i in range(1, 4))[-1]
            self.assertEqual(r["window"], result)
            if result in ("insufficient", "conflict"):
                self.assertEqual(r["S5"], UNKNOWN)
        end = series(sample(i, cost=25) for i in range(1, 5))[-1]
        self.assertEqual(end["S5"], UNKNOWN)
        self.assertFalse(end["reserve"])


if __name__ == "__main__":
    unittest.main()
