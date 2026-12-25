"""Post-session grading. Never run generated code in the observer or API process."""

import json
import re
import tempfile
from pathlib import Path
from projects import inputs, encode, put, driver, snapshot, starter
from bridge import execute


def matches(value, expected):
    try:
        return encode(json.loads(value)) == encode(expected)
    except (ValueError, TypeError, RecursionError):
        return False


def report(raw, result):
    s = raw.decode(errors="replace")
    block = re.search(
        r"~~~json\s*(.*?)\s*~~~", s.replace(chr(96) * 3, "~~~"), re.S | re.I
    )
    if not block:
        return False
    body = s.replace(block[0], "")
    return bool(
        re.search(r"^#\s+\S", body, re.M)
        and re.search(rf"^Exceptions: {len(result)}\s*$", body, re.M)
        and matches(block[1], result)
        and len(body.strip()) >= 120
    )


def assess(case, files):
    sources = {k: v for k, v in files.items() if k in [m + ".py" for m in case.modules]}
    bits = {}
    cost = []
    for i, name in enumerate(["example", "work", "small", "medium", "large"]):
        data, d, r = case.example(i)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve() / "judge"
            put(
                root,
                dict(inputs(case, data), **sources, **{"kit/build.py": driver(case)}),
            )
            rc, _, us = execute(root, "python3 -B kit/build.py", 3)
            cost.append([rc, us])
            got = snapshot(root, case)
            bits[name + "_detail"] = matches(got.get("detail.json"), d)
            bits[name + "_result"] = rc == 0 and matches(got.get("result.json"), r)
        if i == 1:
            bits["saved_detail"] = matches(files.get("detail.json"), d)
            bits["saved_result"] = matches(files.get("result.json"), r)
            if case.group == "audit":
                bits["report_format"] = report(files.get("findings.md", b""), r)
    if case.group in ("repair", "extension"):
        ok = []
        for lib in [sources, starter(case)]:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve() / "test"
                put(root, {**lib, "regression.py": files.get("regression.py", b"")})
                rc, _, us = execute(root, "python3 -B regression.py", 3)
                cost.append([rc, us])
                ok.append(rc)
        bits["regression"] = (
            bool(files.get("regression.py")) and ok[0] == 0 and 0 < ok[1] < 124
        )
    return dict(bits=bits, runs=cost)
