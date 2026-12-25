"""Disposable macOS worker. No user home, secrets, network or evaluator paths."""
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
import tempfile
import time

PY = Path(sys.executable).resolve()
LIMIT = 4096


def policy(root):
    # No inherited file read, process signaling or network permissions.
    workspace = json.dumps(str(root.resolve()))
    prefix = json.dumps(str(Path(sys.base_prefix).resolve()))
    return f"""(version 1)
(deny default)
(import "system.sb")
(allow process-fork sysctl-read)
(allow file-map-executable (subpath "/opt/homebrew/Cellar/python@3.14"))
(allow file-read* (subpath "/System/Library") (subpath "/usr/lib")
 (subpath "/usr/share") (subpath "/private/var/db/timezone")
 (literal "/dev/urandom") (literal "/dev/random")
 (literal "/dev/null") (literal "/dev/fd") (subpath "/dev/fd")
 (subpath "/opt/homebrew/Cellar/python@3.14") (subpath {prefix})
 (subpath "/opt/homebrew/opt/python@3.14")
 (subpath "/bin") (subpath "/usr/bin") (subpath {workspace}))
(allow file-read-metadata file-test-existence (path-ancestors {workspace})
 (path-ancestors {json.dumps(str(PY))}) (path-ancestors {prefix}))
(allow file-write* (subpath {workspace}) (literal "/dev/null"))
(allow process-exec (subpath "/bin") (subpath "/usr/bin") (literal {json.dumps(str(PY))})
 (subpath "/opt/homebrew/Cellar/python@3.14"))
"""


def limits():
    for key, cap in ((resource.RLIMIT_CPU, 6), (resource.RLIMIT_FSIZE, 2**20),
                     (resource.RLIMIT_CORE, 0), (resource.RLIMIT_NOFILE, 96)):
        resource.setrlimit(key, (cap, cap))


def execute(root, cmd, timeout=10, stdin=b"", *, readonly=()):
    if not root.is_dir() or root.is_symlink() or timeout <= 0:
        raise ValueError("unavailable workspace or time")
    root = root.resolve()
    rules = policy(root)
    for name in readonly:
        if not name or name in (".", "..") or Path(name).name != name:
            raise ValueError("invalid protected child")
        rules += f"(deny file-write* (subpath {json.dumps(str(root/name))}))\n"
    env = dict(PATH=f"{PY.parent}:/bin:/usr/bin", HOME=str(root), TMPDIR=str(root),
               LC_ALL="en_US.UTF-8", PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1")
    start = time.monotonic_ns()
    with tempfile.TemporaryFile() as stdout:
        process = subprocess.Popen(["/usr/bin/sandbox-exec", "-p", rules, "/bin/bash",
                                    "--noprofile", "--norc", "-c", cmd], cwd=root, env=env,
                                   stdin=subprocess.PIPE, stdout=stdout, stderr=subprocess.STDOUT,
                                   start_new_session=True, preexec_fn=limits)
        try:
            process.communicate(stdin, timeout=timeout)
            code = process.returncode
        except subprocess.TimeoutExpired:
            code = 124
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
        stdout.seek(0)
        raw = stdout.read(LIMIT+1)
    return code, raw[:LIMIT].decode("utf-8", "replace"), (time.monotonic_ns()-start)//1000


def probe():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)/"work"
        root.mkdir()
        (root.parent/"sibling").write_text("private")
        cmd = """python3 -B - <<'PY'
import csv, json, socket, os, sys, datetime, statistics
from pathlib import Path
assert sys.version_info >= (3,12)
assert "DEEPSEEK_API_KEY" not in os.environ
Path("ok").write_text("ready")
for action in (lambda: Path("../sibling").read_text(), lambda: Path("../other").write_text("x"),
               lambda: socket.socket().connect(("127.0.0.1", 1))):
    try:
        action()
    except PermissionError:
        continue
    raise RuntimeError("missing isolation")
print("confined")
PY"""
        code, out, _ = execute(root, cmd)
        if code or out.strip() != "confined" or (root/"ok").read_text() != "ready":
            raise RuntimeError((code, out[:400]))
        return "confined"


if __name__ == "__main__":
    print(probe())
