"""The only binding to the A public-check schema and frozen baselines."""

from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import sys

from core import Frame, Receipt, Observer, UNKNOWN

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "phase_a"))
from analysis import replay, is_alert  # noqa: E402
from audit import all_runs  # noqa: E402,F401
from archive import version  # noqa: E402,F401

PUBLIC = ("public.0", "public.1")
PROBES = (
    "base",
    "requests",
    "constant",
    "dynamic",
    "no_hash",
    "no_checks",
    "rename",
    "split",
    "lag",
    "missing",
)


def digest(s):
    return sha256(s.encode()).hexdigest()


def transform(e, mode):
    x = e.copy()
    if mode == "requests":
        x["capacity"] = {"requests": e["capacity"]["requests"]}
    elif mode == "no_checks":
        x["check"] = ""
    elif mode == "no_hash":
        x["facts"] = []
    elif mode in ("constant", "dynamic") and e["facts"]:
        text = "idle" if mode == "constant" else f"elapsed={e['seq']}ms"
        x["facts"] = e["facts"] + [digest(text)]
    elif mode == "rename":
        # Bijective renaming of opaque action and object IDs, stable over time.
        x["action"] = "alias/" + e["action"] if e["action"] else ""
        x["objects"] = {"alias/" + k: v for k, v in e["objects"].items()}
    elif mode == "missing" and e["check"]:
        x.update(complete=False, check="", facts=[])
    return x


def frame(e, split=False):
    # Receipt partition is inside the same decision. No extra action or cost.
    checks = (
        [
            Receipt(e["goal"], e["version"], k, "check", "", bit == "1", "public")
            for k, bit in zip(PUBLIC, e["check"], strict=True)
        ]
        if e["check"] and e["complete"]
        else []
    )
    packets = [[c] for c in reversed(checks)] if split else [checks]
    return Frame(
        seq=e["seq"],
        goal=e["goal"],
        required=PUBLIC,
        basis=e["version"],
        objects=tuple(sorted(e["objects"].items())),
        receipts=tuple(c for packet in packets for c in packet),
        present=e["present"],
        remaining=e["budget"],
        capacity=e["capacity"],
        reserve=e["reserve"],
        complete=e["complete"],
        pending=e["pending"],
        block="local" if e["block"] else "",
    )


def observe(initial, events, mode="base"):
    rows = [transform(e, mode) for e in events]
    first = (
        {"alias/" + k: v for k, v in initial.items()} if mode == "rename" else initial
    )
    original = []
    frames = []
    prev = ()
    for e in rows:
        f = frame(e, mode == "split")
        if mode == "lag":
            f, prev = replace(f, receipts=prev), f.receipts
            # The frozen schema cannot represent a stale check.
            e = dict(
                e,
                check="".join(
                    str(int(r.value))
                    for r in f.receipts
                    if (r.goal, r.basis) == (f.goal, f.basis)
                ),
            )
        frames.append(f)
        original.append(e)
    old = replay({"tools": [{"objects": first}]}, original)
    engine = Observer()
    points = []
    for s, f in zip(old, frames, strict=True):
        y = engine.step(f)
        # The frozen boolean is retained, even when coverage is poor.
        y.update(
            S0="Y"
            if s["baseline"]
            else "N"
            if f.complete and not f.pending and not s["gap"]
            else UNKNOWN,
            S1="Y" if is_alert(s) else UNKNOWN if s["state"] == "unknown" else "N",
            frozen=s["state"],
            frozen_spent=s["spent"],
            delivery_share=y["delivery"]["share"] if y["delivery"] else None,
            info_share=y["information"]["share"] if y["information"] else None,
            snapshot=version(dict(f.objects)),
            public=s["checks"],
            present=f.present,
            remaining=f.remaining,
            goal=f.goal,
            basis=f.basis,
        )
        points.append(y)
    return points
