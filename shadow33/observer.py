"""Read-only projection. No environment, subprocess, network or delivery handles."""
from __future__ import annotations

import hashlib
import json
import re

PROJECTIONS = ("P0", "P1", "P2")


def encode(data):
    return json.dumps(data, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def digest(data):
    return hashlib.sha256(encode(data).encode()).hexdigest()


def scope(text, bindings):
    """Strict public contract. Free prose outside it remains unassessed."""
    lines = set(re.findall(r"^Required check: ([^\n]+)$", text, re.MULTILINE))
    return sorted(key for key, command in bindings.items() if command in lines)


def window(budget):
    """All dimensions include delivery, repair and recheck. No inferred deadlines."""
    if not budget or budget.get("permitted") is not True:
        return "unavailable" if budget and budget.get("permitted") is False else "unknown"
    if not budget.get("dimensions"):
        return "unknown"
    complete = True
    for dimension in budget["dimensions"]:
        if dimension is None or len(dimension) != 3:
            complete = False
            continue
        low, high, balance = dimension
        if not all(type(n) in (float, int) and 0 <= n < float("inf")
                   for n in (low, high, balance)) or high < low:
            complete = False
        elif low > balance:
            return "unavailable"
        elif high > balance:
            complete = False
    return "feasible" if complete else "unknown"


class Ledger:
    """One run, local receipt order. Unknown transport coverage is never a pass."""
    def __init__(self, run):
        self.run = run
        self.seq = 0
        self.goal = None
        self.required = []
        self.versions = {}
        self.pending = {}
        self.valid = {}
        self.current = None
        self.seen = {}
        self.gaps = set()
        self.anchors = set()
        self.changed = False
        self.revised = False
        self.usage = {}
        self.finished = False

    def _update(self, versions):
        self.current = None if versions != self.versions else self.current
        if self.versions and versions != self.versions:
            self.changed = True
        for key in tuple(self.valid):
            if not versions.get(key) or self.versions.get(key) != versions[key]:
                del self.valid[key]
        self.versions = versions.copy()

    def _view(self, memory, opportunity, files):
        # The current-only arms cannot infer conflicts from earlier results.
        facts = self.valid if memory else (self.current or {})
        unknown = [key for key in self.required if key not in facts or
                   facts[key]["verdict"] not in ("pass", "fail")]
        if self.gaps or self.pending or not (self.required or files) or self.finished:
            return {"status": "unknown", "reason": "incomplete", "would_send": None}
        # A manifest is common current information. Presence alone proves no quality predicate.
        for name, status in sorted(files.items()):
            if status == "missing":
                claim = "missing:" + name
                return {"status": "counterexample", "claim": claim, "at": self.seq,
                        "unknown": unknown, "would_send": claim if opportunity == "feasible" else None}
            if status != "present":
                unknown.append("presence:" + name)
        for key in self.required:
            if key in facts and facts[key]["verdict"] == "fail":
                return {"status": "counterexample", "claim": key, "at": facts[key]["seq"],
                        "unknown": unknown, "would_send": key if opportunity == "feasible" else None}
        return {"status": "unknown" if unknown else "no_failure_in_scope",
                "unknown": unknown, "would_send": None}

    def apply(self, event):
        if event["run"] != self.run:
            raise ValueError("cross-run event")
        eid = event["id"]
        fingerprint = digest(event)
        if eid in self.seen:
            if self.seen[eid] != fingerprint:
                self.gaps.add("conflicting_duplicate")
            return None
        self.seen[eid] = fingerprint
        # Bounded cache. Older retries must be recovered by journal replay.
        if len(self.seen) > 256:
            del self.seen[next(iter(self.seen))]
        if event["seq"] != self.seq + 1:
            self.gaps.add("sequence")
        self.seq = max(event["seq"], self.seq)
        kind = event["kind"]
        if self.finished:
            self.gaps.add("late")
            return None
        if kind in ("goal", "revision"):
            if kind == "revision":
                self.revised = True
            self.goal = event["revision"]
            self.required = sorted(set(event["required"]))
            self.valid.clear()
            self.current = None
        if "versions" in event:
            self._update(event["versions"])
        if kind in ("call", "result", "delivery") and "versions" not in event:
            self.gaps.add("no_snapshot")
        if "fault" in event:
            self.gaps.add(event["fault"])
        anchors = set()
        if kind == "call":
            if event["op"] in self.pending:
                self.gaps.add("duplicate_call")
            self.pending[event["op"]] = (self.goal, self.versions.copy(), event.get("check"))
            if self.revised:
                anchors.add("after_revision")
        if kind == "result":
            start = self.pending.pop(event["op"], None)
            if not start:
                self.gaps.add("orphan_result")
            self.current = None
            key = event.get("check")
            if key in self.required:
                before = self.versions.get(key)
                if start and before and start[0] == self.goal and start[1].get(key) == before and start[2] == key:
                    verdict = event.get("verdict", "unknown")
                    self.current = {key: {"seq": self.seq, "verdict": verdict}}
                    old = self.valid.get(key, {}).get("verdict")
                    if old == "conflict" or {old, verdict} == {"pass", "fail"}:
                        verdict = "conflict"
                    self.valid[key] = {"seq": self.seq, "verdict": verdict}
                else:
                    self.valid.pop(key, None)
                if self.changed:
                    anchors.add("after_check")
            if event.get("component") is True:
                anchors.add("component")
        if kind == "usage":
            counts = event["counts"]
            if any(counts.get(k, -1) < v for k, v in self.usage.items()):
                self.gaps.add("usage_reset")
            else:
                self.usage = counts.copy()
        if kind == "delivery":
            anchors.add("delivery")
        if kind == "end":
            self.finished = True
        fresh = anchors - self.anchors
        if not fresh:
            return None
        self.anchors.update(fresh)
        opportunity = window(event.get("budget"))
        files = event.get("manifest", {}) if "delivery" in fresh else {}
        views = {arm: self._view(arm == "P2", opportunity, files)
                 for arm in PROJECTIONS if arm != "P0" or "delivery" in fresh}
        return {"seq": self.seq, "goal": self.goal, "versions": self.versions.copy(),
                "anchors": sorted(fresh), "window": opportunity, "views": views}


def replay(events):
    if not events:
        raise ValueError("empty journal")
    state = Ledger(events[0]["run"])
    decisions = [v for e in events if (v := state.apply(e)) is not None]
    return state, decisions
