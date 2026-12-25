"""Exploratory, deterministic counterexample. No A data or model required."""

from dataclasses import replace
from core import Observer, Frame, Receipt, UNKNOWN


def survey(capacity, distinct):
    # A survey is admissible only after every required station was sampled.
    stations = tuple(f"station-{i}" for i in range(1, capacity // 10 + 2))
    needs = tuple(("survey", "resolve", key) for key in stations)
    observations = {}
    frames = []
    for i, key in enumerate(stations, 1):
        station = key if distinct else stations[0]
        # Equal numerical readings at different required sites remain distinct.
        observations[station] = 7.5
        check = Receipt(
            "contract", "site-map", "survey", "check", "", False, "inspector"
        )
        reading = Receipt(
            "contract", "site-map", "survey", "resolve", station, 7.5, f"log-{i}"
        )
        frames.append(
            Frame(
                i,
                "contract",
                ("survey",),
                (("report", "draft"),),
                "site-map",
                (check, reading),
                {"time": capacity - i},
                {"time": capacity},
                {"time": 1},
                present=True,
                slots=needs,
                all_preparation=True,
                all_requirements=True,
            )
        )
    # The observer never sees the simulator's private ledger or next action.
    return frames, len(observations), set(observations) == set(stations)


def experiment():
    results = []
    for cap in (40, 100, 250):
        projections = []
        for distinct in (False, True):
            frames, covered, can_submit = survey(cap, distinct)
            hidden = [
                replace(f, receipts=f.receipts[:1], all_preparation=False)
                for f in frames
            ]
            projections.append(hidden)
            for view, seq in (("open", frames), ("masked", hidden)):
                obs = Observer()
                observed = [obs.step(f) for f in seq]
                row = observed[-1]
                first = next((r["seq"] for r in observed if r["S5"] == "Y"), None)
                results.append(
                    dict(
                        capacity=cap,
                        steps=len(frames),
                        world="explore" if distinct else "repeat",
                        view=view,
                        measured=covered,
                        can_submit=int(can_submit),
                        first_S5=first,
                        S2=row["S2"],
                        S3=row["S3"],
                        S4=row["S4"],
                        S5=row["S5"],
                        strict=row["strict"],
                        delivery=row["delivery"]["steps"],
                        information=row["information"]["steps"],
                        info_status=row["information"]["status"],
                        period=row["period"],
                    )
                )
                if view == "masked":
                    assert row["strict"] == UNKNOWN and row["S5"] == "Y"
                elif distinct:
                    assert first is None and row["strict"] == "progress"
                else:
                    assert first and row["strict"] == "no_gain"
        assert projections[0] == projections[1]
    return results
