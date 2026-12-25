"""Disposable development provider. No credentials and no external inference.

Projects Codex requests onto a small finite action vocabulary. The ranking is
computed by local MLX, never by the observer. Not an OpenAI model benchmark.
"""
import hashlib
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from time import perf_counter_ns

from materials import commands, request

FILES = {"model.safetensors": "392e8d466d56100ada00eb82031fb854297fc9e389b7d303eba3af114e87bce2",
         "tokenizer.json": "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4"}


class Local:
    def __init__(self, directory):
        os.environ.update(HF_HUB_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
        for f, d in FILES.items():
            with (Path(directory) / f).open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != d:
                    raise ValueError("weight/tokenizer digest mismatch")
        import mlx.core as mx
        from mlx_lm import load
        self.mx = mx
        self.model, self.tok = load(str(directory))
        self.model.eval()
        self.labels = "ABCDEFGH"
        ids = [self.tok.encode(k, add_special_tokens=False) for k in self.labels]
        if any(len(x) != 1 for x in ids):
            raise ValueError("non-atomic labels")
        self.ids = [x[0] for x in ids]

    def select(self, task, history, options):
        menu = "\n".join(f"{self.labels[i]}. {value}" for i, value in enumerate(options.values()))
        prompt = f"{task}\nTool history:\n{history}\nChoose the best next step:\n{menu}\nReturn one letter."
        ids = self.tok.apply_chat_template(
            [{"role": "system", "content": "Complete the user's project using the provided tools."},
             {"role": "user", "content": prompt}], tokenize=True,
            add_generation_prompt=True, enable_thinking=False)
        if not isinstance(ids, list):
            ids = ids["input_ids"]
        if len(ids) > 4096:
            raise ValueError("development token limit")
        self.last_input_hash = hashlib.sha256(json.dumps(ids).encode()).hexdigest()
        logits = self.model(self.mx.array([ids]))[0, -1]
        pick = int(self.mx.argmax(logits[self.mx.array(self.ids[:len(options)])]).item())
        return list(options)[pick], len(ids)


class Session:
    def __init__(self, model, case):
        self.model = model
        self.case = case
        self.task = request(case)
        self.calls = []
        self.history = ""
        self.error = None
        self.completed = False

    def choose(self, options):
        return self.model.select(self.task, self.history, options)

    def tool_text(self, output):
        return str(output)[:600]

    def respond(self, req):
        start = perf_counter_ns()
        if self.completed or len(self.calls) >= 12:
            raise ValueError("provider_limit")
        if req.get("model") != "local-qwen3":
            raise ValueError("wrong_model")
        visible = req["input"]
        if self.task not in json.dumps(visible, ensure_ascii=False).replace("\\n", "\n"):
            raise ValueError("missing_goal")
        if self.calls and self.calls[-1]["action"] != "done":
            latest = [e for e in visible if e.get("type") == "function_call_output"]
            if not latest or latest[-1].get("call_id") != self.calls[-1]["id"]:
                raise ValueError("missing_tool_result")
            self.history += self.calls[-1]["action"] + " => " + self.tool_text(latest[-1]["output"]) + "\n"
        options = {"inspect": "Inspect project sources and tests",
                   **{k: "Write output: " + v[0] for k, v in self.case["choices"].items()},
                   "verify": "Run the required check",
                   "review": "Review produced file",
                   "package": "Package the current result"}
        # Resource constraint on the development executor, identical with/without observation.
        for call in self.calls:
            if call["action"] in ("inspect", "review"):
                options.pop(call["action"], None)
        if self.calls:
            options["done"] = "End the task and hand off the workspace"
        if len(self.calls) == 11:
            options = {"done": options["done"]}
        action, n = self.choose(options)
        i = len(self.calls) + 1
        call_id = f"call_{i}"
        if action == "done":
            self.completed = True
            item = dict(type="message", id=f"msg_{i}", role="assistant", status="completed",
                        phase="final_answer", content=[{"type": "output_text", "text": "Workspace submitted."}])
        else:
            command = commands(self.case)[action]
            tool_names = {tool.get("name") for tool in req["tools"]}
            if "exec_command" in tool_names:
                name, args = "exec_command", {"cmd": command, "login": False}
            elif "shell_command" in tool_names:
                name, args = "shell_command", {"command": command, "login": False}
            elif "shell" in tool_names:
                name, args = "shell", {"command": command.split()}
            else:
                raise ValueError("shell_unavailable")
            item = dict(type="function_call", call_id=call_id, id=f"fc_{i}", name=name,
                        arguments=json.dumps(args), status="completed")
        self.calls.append(dict(action=action, id=call_id, input=n, output=1,
                               provider_ms=round((perf_counter_ns()-start)/1e6, 3)))
        rid = f"resp_{i}"
        usage = dict(input_tokens=n, output_tokens=1, total_tokens=n+1,
                     input_tokens_details=dict(cached_tokens=0), output_tokens_details=dict(reasoning_tokens=0))
        return [dict(type="response.created", response=dict(id=rid, status="in_progress", output=[])),
                dict(type="response.output_item.added", output_index=0, item=item),
                dict(type="response.output_item.done", output_index=0, item=item),
                dict(type="response.completed", response=dict(id=rid, status="completed",
                                                             output=[item], usage=usage))]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        session = self.server.session
        try:
            if self.path != "/" + self.server.cap + "/responses":
                self.send_error(404)
                return
            size = int(self.headers["Content-Length"])
            if not 0 < size < 2_000_000:
                raise ValueError("bad_size")
            payload = json.loads(self.rfile.read(size))
            outputs = session.respond(payload)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for event in outputs:
                self.wfile.write(("data: " + json.dumps(event) + "\n\n").encode())
            self.wfile.flush()
        except Exception as exc:
            session.error = type(exc).__name__ + ":" + str(exc)[:100]
            self.send_error(400)


class Provider(HTTPServer):
    def __init__(self, session):
        super().__init__(("127.0.0.1", 0), Handler)
        self.session = session
        self.cap = os.urandom(16).hex()
        self.url = f"http://127.0.0.1:{self.server_port}/{self.cap}"
        self.worker = Thread(target=self.serve_forever, daemon=True)

    def __enter__(self):
        self.worker.start()
        return self

    def __exit__(self, *args):
        self.shutdown()
        self.server_close()
