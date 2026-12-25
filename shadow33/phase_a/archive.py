"""Rebuild all observed versions offline. Never execute a program from an archive."""

import argparse
import gzip
import time
import json
from pathlib import Path
import run
from judge import assess
from projects import deliverables, encode, sha

OUT = Path(__file__).resolve().parent / "results"
ARCHIVE = OUT / "events.json.gz"


def version(objects):
    return sha(encode(objects).encode())


def load_files(folder, objects, case):
    run.require(objects.keys() <= set(deliverables(case)), "unexpected object")
    result = {}
    for k, h in objects.items():
        run.require(len(h) == 64 and h.isalnum(), "invalid id")
        path = folder / h
        run.require(not path.is_symlink() and path.is_file(), "invalid file")
        raw = path.read_bytes()
        run.require(sha(raw) == h, "snapshot mismatch")
        result[k] = raw
    return result


def grade(key):
    folder = run.ROOT / key
    rows = run.read(folder)
    run.require(
        (run.settled(rows) or run.interrupted(rows)) and rows[0]["case"] == key,
        "open session",
    )
    case = run.CASES[key]
    grades = {}
    for event in rows:
        if event["kind"] in ("start", "tool"):
            objects = event["objects"]
            digest = version(objects)
            if digest not in grades:
                files = load_files(folder, objects, case)
                grades[digest] = assess(case, files)
    print(key, len(grades), "versions", flush=True)
    return dict(events=rows, grades=grades)


def load():
    return json.loads(gzip.decompress(ARCHIVE.read_bytes()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--grade-private", action="store_true", required=True)
    p.add_argument("--verify-only", action="store_true")
    p.add_argument(
        "--follow",
        action="store_true",
        help="Wait only for closed journals in this batch",
    )
    args = p.parse_args()
    if not args.verify_only:
        run.require(not ARCHIVE.exists(), "already archived")
    records = []
    for k in run.ORDER:
        if args.follow:
            until = time.monotonic() + 720
            while time.monotonic() < until:
                f = run.ROOT / k / "events.jsonl"
                if f.exists() and b'"kind":"close"' in f.read_bytes():
                    break
                time.sleep(3)
        records.append(grade(k))
    if args.verify_only:
        prior = load()

        def outcomes(r):
            return [
                (x["events"], {k: v["bits"] for k, v in x["grades"].items()}) for x in r
            ]

        run.require(outcomes(records) == outcomes(prior), "regrade mismatch")
    else:
        OUT.mkdir(exist_ok=True)
        with ARCHIVE.open("xb") as f:
            f.write(gzip.compress(encode(records).encode(), mtime=0))
