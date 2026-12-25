"""Reconcile the round 18 archive. Kept separate from the A observer."""

import sys
from collections import Counter
from pathlib import Path
from core import joint_tick, period, peak_update

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "state_framework"))
import runs  # noqa: E402


def verify():
    m = runs.m
    expected = {
        (x["part"], x["rid"], x["k"]): x
        for x in runs.compressed(runs.DATA / "closed.jsonl.gz")
    }
    counts = Counter()
    for run in runs.runs():
        part, _, rid, cap, goal, needs, permit, batch = run
        state = m.initial(goal, needs, cap, permit)
        counts["runs"] += 1
        gap = quiet = 0
        peak = set()
        history = []
        for k, ((e, snaps, _), row) in enumerate(
            zip(batch, runs.replay(run), strict=True), 1
        ):
            ref = expected.pop((part, rid, k))
            assert row == ref
            # Use the original transition but independently rebuild diagnostics.
            x = m.apply(state, e)
            if e["edit"] and e["edit"][3]:
                gap = quiet = 0
                peak = set(snaps[1])
            peak = peak_update(peak, set(x["M1"]))
            gain = any(a for a, b in x["M2"][1:])
            gap = 0 if gain else gap + 1
            quiet = joint_tick(quiet, gain, x["M3"] == "prep", x["M3"] == m.U)
            if (
                x["M3"] == "none"
                and not any(a or b for a, b in x["M2"])
                and not e["edit"]
                and not e["peer"]
                and e["chosen"] is None
            ):
                history.append((e["action"], m.revision(state)))
            else:
                history = []
            assert len(peak) - len(x["M1"]) == ref["D02"]
            assert [gap, quiet] == ref["D05"]
            assert period(history[-8:]) == ref["D06"]
            counts["points"] += 1
            counts["joint_unknown"] += int(quiet == m.U)
            counts["cycles"] += int(ref["D06"] > 0)
            counts["uncapped_extra"] += int(not ref["D06"] and bool(period(history)))
    assert not expected
    return dict(counts)


if __name__ == "__main__":
    print(verify())
