"""Audit the frozen development records and optionally re-read the installed schema."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

from materials import CASES, request
from observer import digest, encode, replay

ROOT = Path(__file__).resolve().parent
EXPECTED = "codex-cli 0.179.0"


def require(check, what):
    if not check:
        raise ValueError(what)


def protocol():
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, CODEX_HOME=tmp)
        version = subprocess.check_output(["codex", "--version"], env=env, text=True).strip()
        require(version == EXPECTED, "build changed, review API before use")
        root = Path(tmp) / "schema"
        subprocess.run(["codex", "app-server", "generate-json-schema", "--out", str(root)],
                       env=env, check=True, stdout=subprocess.DEVNULL, timeout=30)
        methods = {}
        for surface, wanted in {
            "ClientRequest": ["initialize", "thread/start", "turn/start"],
            "ServerNotification": ["item/started", "item/completed", "turn/started", "turn/completed",
                                   "thread/tokenUsage/updated", "turn/diff/updated", "turn/plan/updated"]
        }.items():
            raw = json.loads((root / (surface + ".json")).read_text())
            names = {t["properties"]["method"]["enum"][0] for t in raw["oneOf"]}
            require(set(wanted) <= names, "missing method")
            methods[surface] = wanted
        def schema(name):
            return json.loads((root / "v2" / (name + ".json")).read_text())
        item = schema("ItemCompletedNotification")
        types = {t["properties"]["type"]["enum"][0]: t["properties"]
                 for t in item["definitions"]["ThreadItem"]["oneOf"]}
        command = ["id", "cwd", "command", "status", "durationMs", "exitCode", "aggregatedOutput"]
        require(set(command) <= types["commandExecution"].keys(), "missing tool fields")
        require("phase" in types["agentMessage"], "no message phase")
        require("phase" not in next(t for t in item["definitions"]["ThreadItem"]["oneOf"]
                                   if t["properties"]["type"]["enum"] == ["agentMessage"])["required"],
                "review phase optionality")
        total = schema("ThreadTokenUsageUpdatedNotification")["definitions"]["TokenUsageBreakdown"]
        require({"inputTokens", "outputTokens", "cachedInputTokens"} <= total["properties"].keys(),
                "missing token breakdown")
        return dict(version=version, methods=methods, command=command,
                    phase_required=False, schema_only=["turn/diff/updated", "turn/plan/updated"])


def inspect(path):
    run = json.loads(path.read_text())
    name = run["run"]
    require(run["kind"] == "development_only" and not run["real_publish"], "scope")
    require(run["cli"] == EXPECTED and run["terminal"] == "completed", "CLI or terminal")
    require(run["outbound"] == ["initialize", "initialized", "thread/start", "turn/start"], "write back")
    sh = run["shadow"]
    events = sh["events"]
    require(events[0]["revision"] == digest(request(CASES[name])), "different natural request")
    require(events[0]["kind"] == "goal" and events[-1]["kind"] == "end", "bounds")
    require(all(e["received_us"] <= f["received_us"] for e, f in zip(events, events[1:])), "clock")
    state, views = replay(events)
    require(state.finished and not state.pending and not state.gaps and not sh["gaps"] and not sh["pending"],
            "journal gaps")
    require(views == sh["decisions"], "projection mismatch")
    for d in views:
        require(replay(events[:d["seq"]])[1][-1] == d, "prefix mismatch")
        require(d["window"] == "unknown" and all(x["would_send"] is None for x in d["views"].values()),
                "unsupported eligibility")
        require(all(v.get("at", 0) <= d["seq"] for v in d["views"].values()), "future reference")
    calls = run["model_calls"]
    results = [e for e in events if e["kind"] == "result"]
    tools = run["tool_receipts"]
    require(len(calls) <= 12 and len(tools) <= 11 and run["host_elapsed_ms"] < 120000, "cap")
    require([c["action"] for c in calls] == [e["name"] for e in results]+["done"], "tool mismatch")
    require([[e["status"], e["exit"]] for e in results] == [t[:2] for t in tools], "receipt mismatch")
    require(run["counts"]["thread/tokenUsage/updated"] == len(calls), "missing usage")
    for k in ("input", "output"):
        require(sh["usage"][k+"Tokens"] == state.usage[k+"Tokens"] == sum(c[k] for c in calls),
                "cumulative usage disagreement")
    pricing = sh["measured"]
    for label, stream in (("event", events), ("decision", views)):
        require(pricing[label+"_bytes"] == sum(len(encode(r).encode())+1 for r in stream), "record size")
    d = next(e for e in events if e["kind"] == "delivery")
    last_usage = max(e["received_us"] for e in events if e["kind"] == "usage")
    return dict(run=name, formal=False, published=False, tools=len(tools), requests=len(calls),
                tokens=state.usage, host_ms=run["host_elapsed_ms"], watch=pricing,
                share_of_observed_wall_percent=round(100*pricing["sum_ms"]/run["host_elapsed_ms"], 5),
                bytes=pricing["event_bytes"]+pricing["decision_bytes"],
                events=len(events), anchors=[v["anchors"] for v in views],
                delivery_signals={k:v["status"] for k,v in views[-1]["views"].items()},
                usage_after_message_us=last_usage-d["received_us"],
                terminal_after_message_us=events[-1]["received_us"]-d["received_us"],
                tool_ms=sum(t[2] for t in tools),
                provider_ms=round(sum(c["provider_ms"] for c in calls),3))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--schema", action="store_true")
    checks = {"records": [inspect(ROOT / "development" / (key+".json")) for key in CASES]}
    if cli.parse_args().schema:
        checks["protocol"] = protocol()
    print(json.dumps(checks, indent=2))
