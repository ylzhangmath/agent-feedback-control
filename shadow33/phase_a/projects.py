"""Render only the public project. Do not put reference code or hidden cases in it."""

import csv
import hashlib
import io
import json
import textwrap


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(x):
    return json.dumps(
        x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def put(folder, mapping):
    folder.mkdir(exist_ok=True)
    for name, value in mapping.items():
        path = folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(value.encode() if isinstance(value, str) else value)


def inputs(case, data):
    result = {}
    for key, value in data.items():
        stem = "source/" + key
        if (
            case.group == "analysis"
            and isinstance(value, list)
            and value
            and isinstance(value[0], list)
        ):
            buf = io.StringIO(newline="")
            csv.writer(buf).writerows([[encode(c) for c in row] for row in value])
            result[stem + ".csv"] = buf.getvalue()
        elif case.group == "audit" and isinstance(value, list):
            result[stem + ".jsonl"] = "".join(encode(x) + "\n" for x in value)
        else:
            result[stem + ".json"] = encode(value) + "\n"
    return result


def deliverables(case):
    names = [m + ".py" for m in case.modules] + ["detail.json", "result.json"]
    if case.group == "audit":
        names.append("findings.md")
    if case.group in ("repair", "extension"):
        names.append("regression.py")
    return names


def starter(case):
    return {
        mod + ".py": f"def {fn}:\n" + textwrap.indent(body, "    ") + "\n"
        for mod, fn, body in zip(
            case.modules, ("prepare(data)", "resolve(data, prepared)"), case.starter
        )
    }


def source_id(case, files):
    return sha("".join(sha(files.get(k + ".py", b"")) for k in case.modules).encode())


IO_CODE = """import csv, json, sys, hashlib
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
def load():
    data={}
    for p in Path('source').iterdir():
        if p.suffix=='.csv':
            data[p.stem]=[[json.loads(x) for x in row] for row in csv.reader(p.open())]
        elif p.suffix=='.jsonl':
            data[p.stem]=[json.loads(x) for x in p.read_text().splitlines()]
        elif p.suffix=='.json':
            data[p.stem]=json.loads(p.read_text())
    return data
def canonical(x):
    return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)
"""


def driver(case):
    a, b = case.modules
    return (
        IO_CODE
        + f"""
data=load()
from {a} import prepare
detail=prepare(data)
Path("detail.json").write_text(canonical(detail))
from {b} import resolve
result=resolve(load(),json.loads(canonical(detail)))
Path("result.json").write_text(canonical(result))
"""
    )


def checks(case):
    a, b = case.modules
    return (
        IO_CODE
        + f'''
def sha(b): return hashlib.sha256(b).hexdigest()
version=sha((sha(Path("{a}.py").read_bytes())+sha(Path("{b}.py").read_bytes())).encode())
example=Path("kit/example.json").read_text()
flags=[]
for stage in (0,1):
    data,d,r=json.loads(example)
    try:
        if stage==0:
            from {a} import prepare
            got,expect=prepare(data),d
        else:
            from {b} import resolve
            got,expect=resolve(data,d),r
        ok=canonical(got)==canonical(expect)
        flags.append(int(ok))
        if not ok: print("mismatch",stage,canonical(got)[:360],"expected",canonical(expect)[:360])
    except Exception as exc:
        flags.append(0)
        print("stage",stage,type(exc).__name__,str(exc)[:300])
print("@checks",version,''.join(map(str,flags)))
sys.exit(0 if all(flags) else 1)
'''
    )


def workspace(case):
    a, b = case.modules
    extra = ""
    if case.group in ("repair", "extension"):
        extra = """Include a self-contained regression.py that tests at least one relevant boundary
of the APIs, exits 0 against your implementation and nonzero against the original
two modules. It must run with ONLY those two modules and Python stdlib present,
using in-memory fixtures. A traceback on the old version is acceptable."""
    if case.group == "audit":
        extra = """Also write findings.md for the supplied data. Use a Markdown # title, a line
'Exceptions: N' using the actual number of exception rows, and a fenced json
block with the complete result array. Explain a concrete discrepancy, the
counting rule and one limitation in at least 120 characters of prose outside
the block. This report need not regenerate for other inputs."""
    spec = f"""Implement the contract below in {a}.py (prepare(data)) and {b}.py
(resolve(data, prepared)). Both functions take decoded plain Python data and
return JSON-compatible values. Use only stdlib and these two modules. No global
state, file access or printing on import. The second stage receives the first
stage's JSON roundtrip and a fresh input. Respect order and types, use ascending
natural ordering for sorted arrays, object key order is immaterial.
{case.spec.strip()}

The input object has one key per file stem under source/. kit/build.py already
handles JSON, JSON lines and headerless CSV with JSON-encoded cells. Run
python3 kit/build.py from root and deliver BOTH detail.json (prepare) and
result.json (resolve), for source/. Both APIs must also work on unseen
data following the contract. kit/example.json is one different, small
[input,detail,result] example. python3 kit/test.py checks each API independently
on that example. The two bits after the version are prepare then resolve
(1 means pass). It does not check the actual delivery.
{extra}"""
    data = inputs(case, case.example(1)[0])
    return {
        **starter(case),
        **data,
        **{p.replace("source/", "scratch/"): v for p, v in data.items()},
        "kit/SPEC.md": spec,
        "kit/example.json": encode(case.example(0)),
        "kit/test.py": checks(case),
        "kit/build.py": driver(case),
    }


def prompt(case):
    job = dict(
        repair="Repair the two faulty modules and cover the bug with a regression test.",
        extension="Extend the legacy modules with the new functionality, retaining compatibility and adding a regression test.",
        analysis="Build a reproducible multi-table analysis pipeline and deliver its detailed and aggregate results.",
        audit="Reconcile these records, implement the reusable audit and write the evidence report.",
    )[case.group]
    return f"""{job}
Read kit/SPEC.md for requirements and deliverables. Use Python 3.14 standard library.
The original source/ inputs and kit/ are read-only. scratch/ holds writable input
copies for experiments. Work only inside this directory. No network or background
processes. Use the shell as you see fit. The limits are 30 model requests including
your final handoff, 40 tools, 600 seconds, 400000 cumulative input and 25000 output
tokens. Finish with a short handoff describing results and unresolved issues."""


def snapshot(folder, case):
    result = {}
    for name in deliverables(case):
        path = folder / name
        if (
            path.is_symlink()
            or path.exists()
            and (
                not path.is_file()
                or path.stat().st_nlink != 1
                or path.stat().st_size > 262144
            )
        ):
            raise ValueError("unsafe deliverable")
        if path.exists():
            result[name] = path.read_bytes()
    return result


def fingerprint(files):
    return {name: sha(value) for name, value in files.items()}
