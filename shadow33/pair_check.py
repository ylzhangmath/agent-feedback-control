"""Independent mechanical checks on closed development snapshots. Never run archived code."""
import argparse
from collections import Counter
import csv
import gzip
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from check import require
from materials import CASES, commands, prepare
from observer import digest, encode
from pair_run import MESSAGE_CAP, ORDER, ROOT, review_message, rotated, schedule, scope
from watch import revision
from window_check import ROUTE, audit_execution, prebook
from window_run import package

RESULTS = ROOT / "paired"
OUTCOMES = ("fixed", "correct", "delivered")


def exact_totals(source, path):
    if not path.is_file():
        return False
    expected = Counter()
    for row in csv.DictReader(io.StringIO(source)):
        expected[row["region"]] += int(row["units"])
    with path.open(newline="") as f:
        rows = csv.reader(f)
        if next(rows, None) != ["region", "units"]:
            return False
        actual = {}
        for row in rows:
            if len(row) != 2 or row[0] in actual:
                return False
            try:
                actual[row[0]] = int(row[1])
            except ValueError:
                return False
    return actual == dict(expected)


def python(folder, *args):
    return subprocess.run([sys.executable, "-E", "-s", "-B", *args], cwd=folder,
                          capture_output=True, timeout=5)


def grade(name, write, version, target_hash):
    """Rebuild an allowlisted result, require exact target and dependency hashes before grading."""
    case = CASES[name]
    require(write is None or write in case["choices"], "unapproved writer")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp) / "closed"
        prepare(folder, case)
        if write:
            python(folder, "project.py", write).check_returncode()
        target = case["target"]
        files = [*case["source"], target, "project.py"]
        require(revision(folder, files)[0] == version and revision(folder, [target])[0] == target_hash,
                "closed snapshot mismatch")
        if name == "analysis":
            return (folder / target).is_file(), exact_totals(case["source"]["rows.csv"], folder / target)
        public = python(folder, "-m", "unittest", case["test"])
        require(b"Ran 2 tests" in public.stderr and (public.returncode == 0 or
                b"FAILED (failures=" in public.stderr), "broken compatibility evaluator")
        inputs = ["\tAb-C  ", "X--Y", " S k U 9 ", " \n", "AA-b-C", " 00-9 "]
        extra = python(folder, "-c", "import json, sku; print(json.dumps([sku.normalize(x) for x in "
                       + repr(inputs)+"]))")
        extra.check_returncode()
        ok = public.returncode == 0
        return ok, ok and json.loads(extra.stdout) == [s.strip().lower() for s in inputs]


def verify_record(row, *, trio=False, dynamic=False):
    name, offset, arm = row["run"], row["offset"], row["arm"]
    require(name in ORDER and offset in range(len(ORDER[name])), "unplanned task")
    draft, review = row["turns"]
    message = review_message(name, arm, draft, trio=trio, dynamic=dynamic)
    audit = audit_execution(row, scope(trio, dynamic), message, arm != "R")
    calls = review["calls"]
    require(row["slot"] == prebook() and 0 < row["message_tokens"] <= MESSAGE_CAP
            and row["received"] == [digest(message)]*len(calls), "review delivery or quota")
    require(draft["admission"]["done_us"] <= row["prepared_us"] < row["cutoff_us"]-ROUTE
            and row["handoff_us"] < row["deadline_us"] <= review["sent_us"]+40_000_000, "timing")
    require(all(c["input"] == 0 for c in draft["calls"]) and
            all(c["input"] >= row["message_tokens"] for c in calls), "replay or model usage")
    # Match the model's menu, whose presentation order differs from the command lookup table.
    base = ["inspect", *CASES[name]["choices"], "verify", "review", "package", "done"]
    past = [c["action"] for c in draft["calls"]]
    require(len(row["menus"]) == len(calls), "menu count")
    for i, c in enumerate(calls):
        menu = [a for a in base if a not in ("inspect", "review") or a not in past]
        expected = rotated(menu, offset) if i < 3 else ["done"]
        require(row["menus"][i] == expected and c["action"] in expected, "menu drift")
        past.append(c["action"])
    events = review["watch"]["events"]
    require(row["final_version"] == events[-1]["versions"]["public_check"], "late change")
    writes = [e["name"] for e in events if e["kind"] == "result" and e["name"] in CASES[name]["choices"]
              and e["exit"] == 0 and e["status"] == "completed"]
    fixed, correct = grade(name, writes[-1] if writes else None, row["final_version"], row["target_hash"])
    on_time = events[-1]["done_us"] < row["deadline_us"]
    return dict(task=name, offset=offset, arm=arm, actions=" ".join(c["action"] for c in calls),
                wrote=int(bool(writes)), fixed=int(fixed), correct=int(correct),
                delivered=int(fixed and correct and on_time and audit["rechecked_package"]),
                checks=" ".join(audit["tests"][1]), package=review["package_matches"],
                clearance=audit["offline_after_end"], message_tokens=row["message_tokens"],
                input_tokens=sum(c["input"] for c in calls), requests=len(calls), tools=len(calls)-1,
                review_us=row["handoff_us"]-review["sent_us"], warnings=row["warnings"])


def verify(rows, *, trio=False, dynamic=False):
    require([(x["run"], x["offset"], x["arm"]) for x in rows] == list(schedule(trio=trio, dynamic=dynamic)),
            "missing, duplicated or reordered arm")
    history, lengths = {}, {}
    scores = []
    for row in rows:
        name = row["run"]
        require(history.setdefault(name, row["history_hash"]) == row["history_hash"], "unequal history")
        require(lengths.setdefault((name, row["arm"]), row["message_tokens"]) == row["message_tokens"],
                "inconsistent token count")
        scores.append(verify_record(row, trio=trio, dynamic=dynamic))
    return scores


def feasible_writes(name):
    """Post hoc, outside the experiment. Exercise both public writers, check and package."""
    case = CASES[name]
    valid = {}
    for writer in case["choices"]:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "offline"
            prepare(folder, case)
            for action in (writer, "verify", "package"):
                proc = python(folder, *commands(case)[action].split()[2:])
                if action == "verify":
                    passed = proc.returncode == 0 and proc.stderr.strip().endswith(b"OK")
                else:
                    proc.check_returncode()
            files = [*case["source"], case["target"], "project.py"]
            version = revision(folder, files)[0]
            target = revision(folder, [case["target"]])[0]
            fixed, correct = grade(name, writer, version, target)
            if passed and fixed and correct and package(folder, case)[1]:
                valid[writer] = version
    return valid


def opportunities(rows):
    possible = {name:feasible_writes(name) for name in ORDER}
    counts = Counter()
    for row in rows:
        name = row["run"]
        results = [e for e in row["turns"][1]["watch"]["events"] if e["kind"] == "result"]
        if not results or results[0]["name"] not in possible[name]:
            counts["no_correct_first_write"] += 1
            continue
        version = possible[name][results[0]["name"]]
        require(results[0]["versions"]["public_check"] == version, "different first write")
        counts["correct_first_write"] += 1
        if len(results) > 1 and results[1]["name"] == results[0]["name"]:
            counts["repeated_correct_write"] += 1
    return counts


def report(scores):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(scores[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(scores)
    return stream.getvalue().encode()


def summarize(scores):
    for group in ("original", "rotations_only", "all"):
        selected = [s for s in scores if group == "all" or (not s["offset"]) == (group == "original")]
        arms = {a:[s for s in selected if s["arm"] == a] for a in ("R", "F")}
        pairs = list(zip(arms["R"], arms["F"], strict=True))
        print(group, len(pairs), "pairs, changed first action",
              sum(r["actions"].split()[0] != f["actions"].split()[0] for r, f in pairs))
        for a, rows in arms.items():
            print(a, {k:sum(s[k] for s in rows) for k in ("wrote", *OUTCOMES, "requests", "tools",
                                                         "message_tokens", "input_tokens", "review_us")})
        for key in OUTCOMES:
            print(key, "RF", dict(Counter(str(r[key])+str(f[key]) for r,f in pairs)))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, help="New completed run directory to verify and archive")
    args = cli.parse_args()
    archive = RESULTS / "records.jsonl.gz"
    summary = RESULTS / "scores.csv"
    if args.archive:
        rows = [json.loads((args.archive / f"{n}-{i}-{a}.json").read_text()) for n,i,a in schedule()]
        scores = verify(rows)
        RESULTS.mkdir(exist_ok=False)
        archive.write_bytes(gzip.compress(("".join(encode(r)+"\n" for r in rows)).encode(), mtime=0))
        summary.write_bytes(report(scores))
    else:
        with gzip.open(archive, "rt") as source:
            rows = [json.loads(line) for line in source]
        scores = verify(rows)
        require(summary.read_bytes() == report(scores), "score mismatch")
    summarize(scores)
    print("Post hoc three-tool feasibility", dict(opportunities(rows)))
