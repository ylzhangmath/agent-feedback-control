"""Render the self-contained, offline timeline from audited snapshots."""

import argparse
from pathlib import Path
from audit import all_runs
from analysis import outcomes
from projects import encode

HERE = Path(__file__).resolve().parent
TARGET = HERE / "轨迹回放.html"


def render(runs):
    data = []
    for r in runs:
        t, states, versions = outcomes(r)
        events = {d["tool"]: d for d in states}
        steps = []
        for i, point in enumerate(versions):
            s = events.get(i, {})
            prev = r["tools"][i - 1]["objects"] if i else {}
            now = r["tools"][i]["objects"]
            steps.append(
                dict(
                    id=point["snapshot"][:10],
                    score=point["passed"],
                    public=s.get("public"),
                    label=s.get("state"),
                    novel=s.get("new"),
                    remaining=s.get("requests_left", None if i else 30),
                    changes=sorted(
                        k for k in prev.keys() | now.keys() if prev.get(k) != now.get(k)
                    )
                    if i
                    else [],
                    native=s.get("next_native"),
                    alert=s.get("alert"),
                )
            )
        data.append(
            dict(
                {
                    k: t[k]
                    for k in (
                        "title",
                        "task",
                        "group",
                        "full",
                        "handoff",
                        "delivered",
                        "stop",
                        "first_alert",
                        "first_full",
                        "passed",
                        "total",
                    )
                },
                steps=steps,
            )
        )
    return (
        (HERE / "replay.template.html")
        .read_text()
        .replace("DATA_GOES_HERE", encode(data).replace("<", r"\u003c"))
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    page = render(all_runs())
    if parser.parse_args().write:
        TARGET.write_text(page)
    if page != TARGET.read_text():
        raise ValueError("timeline drift")
