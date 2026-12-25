"""No network inference. Exercise dsh and a real command with two synthetic SSE receipts."""
from pathlib import Path
import tempfile
import time

from shell import execute, probe
from transport import MODEL, compact, drive, require


class Local:
    error = None
    calls = 0
    tools = 0

    def __init__(self, root):
        self.root = root
        self.deadline = time.monotonic()+25

    def model(self, req):
        self.calls += 1
        print("request", self.calls, req["model"], [t["function"]["name"] for t in req["tools"]],
              [(m["role"],len(str(m["content"]))) for m in req["messages"]])
        require(req["model"] == MODEL, "wrong model")
        require([t["function"]["name"] for t in req["tools"]] == ["workspace_shell"], "unexpected tools")
        if self.calls == 1:
            delta = dict(role="assistant", tool_calls=[dict(index=0, id="call1", type="function",
                         function=dict(name="workspace_shell", arguments='{"command":"echo PROBE"}'))])
            finish = "tool_calls"
        else:
            require(self.calls == 2 and "PROBE" in req["messages"][-1]["content"], "missing output")
            delta, finish = dict(role="assistant", content="done"), "stop"
        data = dict(model=MODEL, choices=[dict(index=0, delta=delta, finish_reason=finish)],
                    usage=dict(prompt_tokens=120, completion_tokens=6, total_tokens=126))
        return b"data: "+compact(data)+b"\n\ndata: [DONE]\n\n"

    def tool(self, req):
        require(req == dict(id="call1", command="echo PROBE"), "unexpected tool")
        self.tools += 1
        rc, text, _ = execute(self.root/"work", req["command"])
        require(rc == 0, "shell")
        return text


if __name__ == "__main__":
    print(probe())
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        (root/"work").mkdir()
        driver = Local(root)
        rc = drive(root, driver, "Test the workspace.", debug=True)
        require(not driver.error and rc == 0 and (driver.calls, driver.tools) == (2,1), "transport")
