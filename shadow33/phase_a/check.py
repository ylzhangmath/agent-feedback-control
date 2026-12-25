"""No external API calls. Probe the real local native reminder and grading fixtures."""

from pathlib import Path
import tempfile
import json
import run
from projects import workspace, put, encode, starter, source_id
from judge import assess


class Mock:
    calls = 0

    def __call__(self, payload, seconds):
        self.calls += 1
        req = json.loads(payload)
        assert not any("review_strategy" in str(x) for x in req["messages"])
        if self.calls <= 3:
            delta = dict(
                role="assistant",
                tool_calls=[
                    dict(
                        index=0,
                        id="op" + str(self.calls),
                        type="function",
                        function=dict(
                            name="workspace_shell", arguments='{"command":"echo same"}'
                        ),
                    )
                ],
            )
            finish = "tool_calls"
        else:
            assert self.calls == 4 and b"repeating the exact same tool call" in payload
            delta = dict(role="assistant", content="Done")
            finish = "stop"
        body = dict(
            model=run.wire.MODEL,
            choices=[dict(delta=delta, finish_reason=finish)],
            usage=dict(prompt_tokens=50, completion_tokens=8, total_tokens=58),
        )
        return b"data: " + run.wire.compact(body) + b"\n\ndata: [DONE]\n\n"


def main():
    run.shell.probe()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        work = root / "work"
        example = run.CASES["incremental"]
        put(work, workspace(example))
        for cmd, expected in [
            ("echo x > source/nodes.json", 1),
            ("echo y > kit/test.py", 1),
            ("echo z > scratch/output", 0),
        ]:
            assert run.execute(work, cmd)[0] == expected
        rc, text, _ = run.execute(work, "python3 kit/test.py; true")
        assert not rc and run.PATTERN.findall(text)[0][0] == source_id(
            example, run.snapshot(work, example)
        )
        run.one("incremental", root / "mock", Mock())
        records = run.read(root / "mock")
        assert run.settled(records) and sum(x.get("native", 0) for x in records) == 1
        assert records[-4]["state"]["state"] == "review_strategy"
    for case in run.CASES.values():
        print(case.name, flush=True)
        # Positive controls are built for the offline grader only, not the task.
        a, b = case.modules
        samples = [case.example(i) for i in range(5)]
        lookup = {encode(data): [d, r] for data, d, r in samples}
        assert len(lookup) == 5
        tables = "import json\ntable=" + repr(lookup) + "\n"
        key = 'json.dumps(data,sort_keys=True,ensure_ascii=False,separators=(",",":"))'
        _, d, r = samples[1]
        pos = {
            a + ".py": tables + "def prepare(data):return table[" + key + "][0]\n",
            b + ".py": tables
            + "def resolve(data,prepared):return table["
            + key
            + "][1]\n",
            "detail.json": encode(d),
            "result.json": encode(r),
            "regression.py": f"from {a} import table",
            "findings.md": "# Test\nExceptions: "
            + str(len(r))
            + "\n~~~json\n"
            + encode(r)
            + "\n~~~\n"
            + "x" * 125,
        }
        grade = assess(case, {k: v.encode() for k, v in pos.items()})
        assert all(grade["bits"].values()), (case.name, grade)
        assert not all(
            assess(case, {k: v.encode() for k, v in starter(case).items()})[
                "bits"
            ].values()
        )
    print(
        "24 fixtures, 120 inputs, original/scratch isolation, mock dsh, reminder, graded controls OK"
    )


if __name__ == "__main__":
    main()
