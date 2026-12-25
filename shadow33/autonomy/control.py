"""Only public state belongs here. No test oracle, archive labels or model calls."""
import hashlib
import re
from cases import BRIEFS, COMMON
from transport import require

REQUESTS, TOOLS, SECONDS = 12, 14, 210
INPUT, OUTPUT, MAX_OUT = 160000, 10000, 3072
ORDERS = ("A","B","C","D")
PLAN = ("Inspect the draft and evidence, fix the underlying issue, regenerate the result, "
        "then check the current version and any untested cases before handing off.")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def snapshot(folder, keys):
    result = {}
    for k in keys:
        file = folder/k
        if file.is_symlink() or file.exists() and (not file.is_file() or file.stat().st_nlink != 1
                                                   or file.stat().st_size > 65536):
            raise ValueError("unsafe object")
        result[k] = digest(file.read_bytes()) if file.exists() else None
    return result


def prompt(task, arm, failure):
    require(arm in ORDERS, "arm")
    base = BRIEFS[task]+COMMON
    if arm != "A":
        base += "\nPublic evidence on this draft from python3 verify.py: "+failure
    if arm in "CD":
        base += "\nOptional plan: "+PLAN
    return base


def charge(used, output, hit=0):
    """Peak CNY nanoyuan. Cached input is already included in used."""
    require(all(type(v) is int and v >= 0 for v in (used,output,hit)) and hit <= used, "bad usage")
    return (used-hit)*2000 + hit*40 + output*8000


def reserve(payload, messages, used_in, used_out, requests):
    # Reserve a conservative UTF-8 byte allowance plus framing before making a request.
    ceiling = len(payload)+4096+256*messages
    generation = min(MAX_OUT, OUTPUT-used_out)
    require(0 <= requests < REQUESTS and used_in+ceiling <= INPUT and generation > 0, "budget")
    return ceiling, generation


def classify(cmd):
    if re.fullmatch(r"python3\s+(?:-B\s+)?verify\.py",cmd.strip()):
        return "verify"
    if re.fullmatch(r"python3\s+(?:-B\s+)?report\.py",cmd.strip()):
        return "run"
    return "other"


def update(before, after, kind, rc, public_ok, prior):
    changed = before != after
    if kind == "verify" and not changed:
        return "checked" if rc == 0 and public_ok else ("failed" if rc else "unconfirmed")
    if before["report.py"] != after["report.py"] and before["report.csv"] == after["report.csv"]:
        return "edited"
    if kind == "run" and rc == 0 or changed:
        return "unconfirmed"
    return prior


def advice(status, rc, left, calls, seconds, remaining_in, remaining_out):
    if min(left, calls) < 1 or seconds < 3 or remaining_in < 6000 or remaining_out < 128:
        return "handoff", "Summarize the actual result and any unresolved issues within the remaining budget."
    if rc and status != "failed":
        return "investigate", "The last operation returned nonzero. Check the error before relying on its output."
    if status == "failed":
        return "edit", "The current public check has failed. Revisit the cause in the draft."
    if status == "edited":
        return "run", "The source changed without a new output fingerprint. Consider regenerating the report."
    if status == "unconfirmed":
        return "verify", "The current version lacks a confirmed public pass. Consider running python3 verify.py."
    return "review", "The public check passed. Consider uncovered requirements and regressions before finishing."
