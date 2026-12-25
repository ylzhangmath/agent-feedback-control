"""Bounded local advice. Only the completed public event prefix is visible to the policy."""
import queue

from check import require
from observer import replay

ORDER = {"software": ("DPFR", "PRDF", "FDRP", "RFPD", "RPDF", "FDPR", "PFRD"),
         "analysis": ("DRFP", "PFRD", "RPDF", "FDPR", "PDRF", "RPFD")}
WORK = {"Write": 3, "Check": 2, "Package": 1, "Finish": 0}


def role(name, writers):
    if name in writers:
        return "Write"
    return {"verify": "Check", "package": "Package", "inspect": "Read",
            "review": "Read", "done": "Finish"}[name]


def advice(prefix, writers, used, cap):
    """Prioritize fixing, then testing, then packing. Never distinguish implementations."""
    require(prefix and prefix[-1]["kind"] == "result" and 1 <= used <= cap, "receipt boundary")
    state, _ = replay(prefix)
    results = [e for e in prefix if e["kind"] == "result"]
    require(not state.gaps and not state.pending and not state.finished
            and state.required == ["public_check"] and state.versions.get("public_check")
            and [e["op"] for e in results] == list(range(1, used+1)), "unbound receipts")
    # Both fixtures enter review with a known defect. A write is not proof of a fix.
    need = "Write"
    version = prefix[0]["versions"]
    for e in results:
        action = role(e["name"], writers)
        success = e["status"] == "completed" and e["exit"] == 0
        if action == "Write":
            need = "Check" if success else "Write"
        elif e["versions"] != version:
            need = "Check"
        elif action == "Check":
            if e["verdict"] == "fail":
                need = "Write"
            elif success and e["verdict"] == "pass":
                need = "Package"
            elif need != "Write":
                need = "Check"
        elif action == "Package" and need == "Package" and success and e["component"]:
            need = "Finish"
        version = e["versions"]
    retained = state.valid.get("public_check", {}).get("verdict")
    if need in ("Package", "Finish") and retained != "pass":
        need = "Check"
    left = cap-used
    next_action = need if left or need == "Finish" else "Stop"
    return dict(need=need, left=left, fits=left >= WORK[need], advice=next_action,
                text=f"{left} left. {next_action}.\n")


class ReceiptBridge:
    """Identical receipt rendezvous for all arms. Only D receives new text."""
    def __init__(self, enabled, writers, slot, initial_tokens, cap):
        self.enabled = enabled
        self.writers = frozenset(writers)
        self.slot = slot
        self.tokens = initial_tokens
        self.cap = cap
        self.inbox = queue.Queue(maxsize=slot["tools"])
        self.trace = []

    def before(self, session):
        calls = session.calls[session.base:]
        used = len(calls)
        require(used == len(self.trace) and used < self.slot["requests"], "selection count")
        started = session.clock()
        note = None
        count = 0
        seq = None
        if used:
            timeout = min(2, (session.deadline-started)/1e6)
            require(timeout > 0, "no time for receipt")
            prefix = self.inbox.get(timeout=timeout)
            last = prefix[-1]
            require(last["op"] == used and last["name"] == calls[-1]["action"]
                    and last["kind"] == "result", "unmatched result")
            seq = last["seq"]
            if self.enabled:
                note = advice(prefix, self.writers, used, self.slot["tools"])
                count = len(session.model.tok.encode(note["text"], add_special_tokens=False))
                require(count == 5 and self.tokens+count <= self.cap, "update quota")
                self.tokens += count
                session.history += note["text"]
        ready = session.clock()
        require(ready < session.deadline, "expired decision")
        self.trace.append(dict(used=used, seq=seq, note=note, tokens=count,
                               started_us=started, ready_us=ready))

    def after(self, session):
        step = self.trace[-1]
        step.update(selected_us=session.clock(), input_hash=session.model.last_input_hash)
