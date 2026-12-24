"""Passive Codex stdio notification adapter for a bounded, serialized development workspace."""
import hashlib
import os
from pathlib import Path
import re
import shlex
import stat
from time import perf_counter_ns, thread_time_ns

from observer import Ledger, digest, encode, scope


def revision(root: Path, files):
    """Only flat allowlisted files. No symlink traversal or shell. Max 128 KiB/file."""
    parts = {}
    size = 0
    for name in sorted(set(files)):
        if name in ("", ".", "..") or Path(name).name != name:
            raise ValueError("only flat workspace files")
        try:
            fd = os.open(root / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            parts[name] = None
            continue
        with os.fdopen(fd, "rb") as f:
            s = os.fstat(fd)
            if not stat.S_ISREG(s.st_mode) or s.st_size > 131072 or s.st_nlink != 1:
                raise ValueError("not a bounded regular file")
            data = f.read(131073)
            if len(data) != s.st_size or s.st_mtime_ns != os.fstat(fd).st_mtime_ns:
                raise ValueError("unstable file")
            parts[name] = hashlib.sha256(data).hexdigest()
            size += len(data)
    return digest(parts), size


def unwrapped(command):
    try:
        argv = shlex.split(command)
    except ValueError:
        return ""
    if len(argv) == 3 and argv[0] in ("/bin/zsh", "/bin/bash", "/bin/sh") and argv[1] in ("-lc", "-c"):
        return argv[2]
    return command


def deliverables(goal):
    """A deliberately narrow, English, top-level file contract for development."""
    result = set()
    for line in goal.splitlines():
        match = re.fullmatch(
            r"(?:Produce|Deliver) `?([a-zA-Z0-9][a-zA-Z0-9_-]{0,62}\.(?:csv|json|md|txt))`?"
            r"(?: (?:showing|containing) [^.!?\n]+)?\.?", line)
        if match and not re.search(r"\b(if|unless|optional|possibly|instead|or|may|example)\b",
                                   line, re.I):
            result.add(match.group(1))
    return sorted(result)


def manifest(root, outputs):
    """Check presence only. No recursion, file contents, or symlink resolution."""
    statuses = {}
    for name in outputs:
        if Path(name).name != name or name in (".", "..", ""):
            raise ValueError("invalid output")
        try:
            meta = (root / name).lstat()
            statuses[name] = ("present" if stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1
                              else "unknown")
        except FileNotFoundError:
            statuses[name] = "missing"
        except OSError:
            statuses[name] = "unknown"
    return statuses


def unittest_verdict(item):
    """A missing dependency, nonzero exit, or ERROR alone cannot prove a failed assertion."""
    body = item.get("aggregatedOutput") or ""
    if not re.search(r"^Ran [1-9]\d* tests? in ", body, re.M):
        return "unknown"
    if item.get("status") == "completed" and item.get("exitCode") == 0 and body.strip().endswith("\nOK"):
        return "pass"
    if (item.get("status") == "failed" and item.get("exitCode") == 1
            and re.search(r"^FAILED \(failures=[1-9]\d*\)\s*\Z", body, re.M)):
        return "fail"
    return "unknown"


class Watch:
    """No process handle. Only the host can send a message. No reasoning/text persistence."""
    def __init__(self, run, thread, folder, commands, files):
        self.state = Ledger(run)
        self.thread = thread
        self.turn = None
        self.folder = folder
        self.files = files
        self.commands = commands
        self.events = []
        self.views = []
        self.latency_us = []
        self.cpu_ns = 0
        self.bytes_read = 0
        self.first = perf_counter_ns()
        self.ops = {}
        self.ends = {}
        self.outputs = []

    def accept(self, method, params):
        t = perf_counter_ns()
        cpu = thread_time_ns()
        try:
            self._receive(method, params, (t - self.first) // 1000)
        except (ValueError, KeyError, TypeError, OSError, AttributeError):
            self._append("fault", (t - self.first) // 1000, fault="adapter")
        finally:
            self.cpu_ns += thread_time_ns() - cpu
            self.latency_us.append((perf_counter_ns() - t) / 1000)

    def _append(self, kind, at, key=None, **fields):
        event = dict(seq=len(self.events)+1, run=self.state.run, kind=kind,
                     received_us=at, id=key or f"n{len(self.events)+1}", **fields)
        self.events.append(event)
        decision = self.state.apply(event)
        if decision:
            self.views.append(decision)

    def _snap(self):
        versions = {}
        for key, files in self.files.items():
            versions[key], size = revision(self.folder, files)
            self.bytes_read += size
        return versions

    def start(self, task):
        self.accept("host/goal", {"threadId": self.thread, "goal": task})

    def _receive(self, method, p, at):
        if method not in {"host/goal", "host/revision", "turn/started", "item/started",
                          "item/completed", "thread/tokenUsage/updated", "turn/completed"}:
            return
        if p.get("threadId") != self.thread:
            return
        if method in ("host/goal", "host/revision"):
            self.outputs = deliverables(p["goal"])
            self._append(method.split("/")[1], at, revision=digest(p["goal"]),
                         required=scope(p["goal"], {"public_check": self.commands["verify"]}),
                         versions=self._snap())
            return
        if method == "turn/started":
            if self.turn is not None:
                raise ValueError("single-turn development scope")
            self.turn = p["turn"]["id"]
            self._append("start", at)
            return
        if self.turn is None or self.turn != p.get("turnId", p.get("turn", {}).get("id")):
            raise ValueError("missing or mismatched turn")
        if method == "thread/tokenUsage/updated":
            total = p["tokenUsage"]["total"]
            self._append("usage", at, counts={k: total[k] for k in
                                             ("inputTokens", "outputTokens", "cachedInputTokens")})
            return
        if method == "turn/completed":
            self._append("end", at, status=p["turn"]["status"], versions=self._snap())
            return
        item = p["item"]
        item_type = item["type"]
        if item_type in ("reasoning", "plan", "userMessage"):
            return
        done = method == "item/completed"
        if item_type == "agentMessage":
            if done and item.get("phase") == "final_answer":
                self._append("delivery", at, versions=self._snap(),
                             manifest=manifest(self.folder, self.outputs))
            return
        if item_type != "commandExecution":
            if done:
                self._append("unsupported", at, fault="unmapped_item")
            return
        raw_id = item["id"]
        op = self.ops.setdefault(raw_id, len(self.ops)+1)
        key = (op, done)
        signature = digest(item)
        if key in self.ends:
            if signature != self.ends[key]:
                self._append("fault", at, fault="conflicting_duplicate")
            return
        self.ends[key] = signature
        cmd = unwrapped(item["command"])
        name = next((k for k, v in self.commands.items() if cmd == v), None)
        if name is None or Path(item["cwd"]).resolve() != self.folder.resolve():
            self._append("fault", at, fault="out_of_contract")
            return
        extra = dict(op=op, name=name, check="public_check" if name == "verify" else None,
                     versions=self._snap())
        if done:
            extra.update(exit=item.get("exitCode"), status=item["status"],
                         component=name == "package" and item.get("exitCode") == 0
                         and (self.folder / "draft.zip").is_file(),
                         verdict=unittest_verdict(item) if name == "verify" else "unknown")
        self._append("result" if done else "call", at, **extra)

    def report(self):
        costs = sorted(self.latency_us)
        return dict(events=self.events, decisions=self.views, gaps=sorted(self.state.gaps),
                    pending=len(self.state.pending), usage=self.state.usage,
                    measured=dict(notifications=len(costs), cpu_ms=round(self.cpu_ns/1e6, 4),
                                  sum_ms=round(sum(costs)/1000, 4),
                                  p95_us=round(costs[(95*len(costs)-1)//100], 2),
                                  peak_us=round(costs[-1], 2), snapshot_read_bytes=self.bytes_read,
                                  event_bytes=sum(len(encode(e).encode())+1 for e in self.events),
                                  decision_bytes=sum(len(encode(e).encode())+1 for e in self.views)))
